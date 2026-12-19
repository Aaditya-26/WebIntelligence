import networkx as nx

from pages.models import PageLink, WebPage
from pages.utils import build_page_label_map
from websites.models import CrawlRun


def build_hyperlink_graph(crawl_run: CrawlRun) -> nx.DiGraph:
    """Construct a directed NetworkX graph of internal crawled pages and hyperlinks."""
    graph = nx.DiGraph()

    pages = list(
        WebPage.objects.filter(crawl_run=crawl_run)
        .only('id', 'title', 'canonical_url', 'crawl_depth')
        .order_by('id')
    )
    label_map = build_page_label_map(pages)
    for page in pages:
        graph.add_node(
            page.id,
            title=label_map.get(page.id, page.canonical_url),
            url=page.canonical_url,
            depth=page.crawl_depth,
        )

    internal_links = (
        PageLink.objects.filter(
            crawl_run=crawl_run,
            is_internal=True,
            target_page__isnull=False,
        )
        .values_list('source_page_id', 'target_page_id')
        .distinct()
    )

    for source_id, target_id in internal_links:
        if source_id in graph and target_id in graph and source_id != target_id:
            graph.add_edge(source_id, target_id)

    return graph


def get_adjacency_list(graph: nx.DiGraph) -> list[dict]:
    """Return a sorted adjacency-list representation for display and inspection."""
    rows = []
    for node_id in sorted(graph.nodes()):
        node_data = graph.nodes[node_id]
        neighbors = [
            {
                'id': neighbor_id,
                'title': graph.nodes[neighbor_id].get('title', str(neighbor_id)),
                'url': graph.nodes[neighbor_id].get('url', ''),
            }
            for neighbor_id in sorted(graph.successors(node_id))
        ]
        rows.append(
            {
                'page_id': node_id,
                'title': node_data.get('title', str(node_id)),
                'url': node_data.get('url', ''),
                'in_degree': graph.in_degree(node_id),
                'out_degree': graph.out_degree(node_id),
                'neighbors': neighbors,
            }
        )
    return rows
