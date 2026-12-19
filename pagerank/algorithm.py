from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction
import networkx as nx

from analysis.models import PageRankResult
from pages.models import WebPage
from websites.models import CrawlRun

from .graph_builder import build_hyperlink_graph

DAMPING_MIN = 0.10
DAMPING_MAX = 0.99
DAMPING_DEFAULT = 0.85


@dataclass
class PageRankSummary:
    crawl_run_id: int
    total_nodes: int
    total_edges: int
    iterations: int
    damping_factor: float
    results_saved: int


def compute_iterative_pagerank(
    graph: nx.DiGraph,
    damping: float = 0.85,
    max_iter: int = 100,
    tol: float = 1e-9,
) -> tuple[dict[int, float], int]:
    """Compute PageRank scores iteratively using the power method with dangling-node handling."""
    nodes = list(graph.nodes())
    n = len(nodes)
    if n == 0:
        return {}, 0

    if not (0.0 < damping < 1.0):
        raise ValueError("Damping factor must be strictly between 0 and 1.")

    ranks = {node: 1.0 / n for node in nodes}
    out_degrees = {node: graph.out_degree(node) for node in nodes}
    dangling_nodes = [node for node in nodes if out_degrees[node] == 0]
    base_teleport = (1.0 - damping) / n

    iterations = 0
    for iteration in range(1, max_iter + 1):
        iterations = iteration
        dangling_sum = damping * sum(ranks[node] for node in dangling_nodes) / n
        new_ranks: dict[int, float] = {}

        for node in nodes:
            incoming_sum = sum(
                ranks[pred] / out_degrees[pred]
                for pred in graph.predecessors(node)
                if out_degrees[pred] > 0
            )
            new_ranks[node] = base_teleport + dangling_sum + damping * incoming_sum

        diff = sum(abs(new_ranks[node] - ranks[node]) for node in nodes)
        ranks = new_ranks
        if diff < n * tol:
            break

    return ranks, iterations


def calculate_and_save_pagerank(
    crawl_run: CrawlRun,
    damping: float = 0.85,
    max_iter: int = 100,
    tol: float = 1e-9,
) -> PageRankSummary:
    """Build the crawl graph, run iterative PageRank, and persist scores to pagerank_results."""
    graph = build_hyperlink_graph(crawl_run)
    ranks, iterations = compute_iterative_pagerank(graph, damping=damping, max_iter=max_iter, tol=tol)

    pages_by_id = {
        page.id: page
        for page in WebPage.objects.filter(crawl_run=crawl_run)
    }

    with transaction.atomic():
        PageRankResult.objects.filter(crawl_run=crawl_run).delete()
        records = [
            PageRankResult(
                crawl_run=crawl_run,
                page=pages_by_id[node_id],
                pagerank_score=Decimal(f"{score:.12f}"),
                in_degree=graph.in_degree(node_id),
                out_degree=graph.out_degree(node_id),
                damping_factor=Decimal(f"{damping:.2f}"),
            )
            for node_id, score in ranks.items()
            if node_id in pages_by_id
        ]
        if records:
            PageRankResult.objects.bulk_create(records)

    return PageRankSummary(
        crawl_run_id=crawl_run.id,
        total_nodes=graph.number_of_nodes(),
        total_edges=graph.number_of_edges(),
        iterations=iterations,
        damping_factor=damping,
        results_saved=len(records),
    )
