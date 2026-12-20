import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import F, Window
from django.db.models.functions import RowNumber
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from analysis.models import PageRankResult
from pages.csv_utils import stream_csv_response
from pages.models import PageLink, WebPage
from pages.pagination import paginate_items
from pages.utils import build_page_label_map, extract_url_path
from websites.models import CrawlRun

from .algorithm import (
    DAMPING_DEFAULT,
    DAMPING_MAX,
    DAMPING_MIN,
    calculate_and_save_pagerank,
)

logger = logging.getLogger(__name__)


@login_required
def pagerank_index_view(request):
    """Redirect to the latest completed crawl run's PageRank page, or render empty state."""
    latest_run = CrawlRun.objects.filter(status='completed').order_by('-id').first()
    if latest_run:
        return redirect('pagerank:detail', crawl_run_id=latest_run.id)
    return render(
        request,
        'pagerank/pagerank.html',
        {
            'crawl_run': None,
            'crawl_runs': [],
            'results': [],
            'adjacency_list': [],
            'pagerank_chart_data': {'labels': [], 'scores': [], 'in_degrees': []},
            'damping': 0.85,
        },
    )


@login_required
def pagerank_detail_view(request, crawl_run_id):
    """Display PageRank rankings, In-Degree comparison, Chart.js data, and adjacency list via DB paging."""
    crawl_run = get_object_or_404(CrawlRun.objects.select_related('website'), pk=crawl_run_id)
    crawl_runs = CrawlRun.objects.select_related('website').filter(status='completed').order_by('-id')[:25]

    results_qs = (
        PageRankResult.objects.filter(crawl_run=crawl_run)
        .select_related('page')
        .only(
            'id',
            'page_id',
            'crawl_run_id',
            'pagerank_score',
            'in_degree',
            'out_degree',
            'damping_factor',
            'page__id',
            'page__title',
            'page__canonical_url',
        )
        .annotate(
            pr_rank=Window(
                expression=RowNumber(),
                order_by=[F('pagerank_score').desc(), F('in_degree').desc(), F('page_id').asc()],
            ),
            indegree_rank=Window(
                expression=RowNumber(),
                order_by=[F('in_degree').desc(), F('pagerank_score').desc(), F('page_id').asc()],
            ),
        )
        .order_by('-pagerank_score', '-in_degree', 'page_id')
    )

    pr_page_obj = paginate_items(request, results_qs, param_name='pr_page', size_param='pr_size', default_size=10)
    visible_results = list(pr_page_obj.object_list)
    visible_pages = [r.page for r in visible_results]
    label_map = build_page_label_map(visible_pages)

    pr_page_obj.object_list = [
        {
            'pr_rank': r.pr_rank,
            'indegree_rank': r.indegree_rank,
            'rank_shift': r.indegree_rank - r.pr_rank,
            'display_label': label_map.get(r.page_id) or r.page.title or r.page.canonical_url,
            'obj': r,
        }
        for r in visible_results
    ]

    top_results = list(
        PageRankResult.objects.filter(crawl_run=crawl_run)
        .select_related('page')
        .only(
            'id', 'page_id', 'pagerank_score', 'in_degree', 'out_degree', 'damping_factor',
            'page__id', 'page__title', 'page__canonical_url',
        )
        .order_by('-pagerank_score', '-in_degree', 'page_id')[:20]
    )
    top_indegree = (
        PageRankResult.objects.filter(crawl_run=crawl_run)
        .select_related('page')
        .only('id', 'page_id', 'in_degree', 'pagerank_score', 'page__id', 'page__title', 'page__canonical_url')
        .order_by('-in_degree', '-pagerank_score', 'page_id')
        .first()
    )
    top_label_map = build_page_label_map([r.page for r in top_results])

    chart_results = top_results[:15]
    chart_labels = []
    for r in chart_results:
        lbl = top_label_map.get(r.page_id) or r.page.title or r.page.canonical_url
        title = (r.page.title or '').strip()
        if title and lbl != title and lbl.startswith(title):
            lbl = extract_url_path(r.page.canonical_url)
        chart_labels.append(lbl[:28])
    chart_pr = [round(float(r.pagerank_score), 6) for r in chart_results]
    chart_indegree = [r.in_degree for r in chart_results]

    stored_damping = float(top_results[0].damping_factor) if top_results else 0.85

    total_nodes = WebPage.objects.filter(crawl_run=crawl_run).count()
    total_edges = (
        PageLink.objects.filter(crawl_run=crawl_run, is_internal=True, target_page__isnull=False)
        .values('source_page_id', 'target_page_id')
        .distinct()
        .count()
    )

    # Paginate adjacency list at DB level and fetch outgoing neighbors ONLY for visible rows (max 8 + '+N more').
    adj_pages_qs = (
        WebPage.objects.filter(crawl_run=crawl_run)
        .only('id', 'title', 'canonical_url')
        .order_by('id')
    )
    adj_page_obj = paginate_items(request, adj_pages_qs, param_name='adj_page', size_param='adj_size', default_size=10)
    visible_adj_pages = list(adj_page_obj.object_list)
    visible_adj_ids = [p.id for p in visible_adj_pages]
    adj_label_map = build_page_label_map(visible_adj_pages)

    deg_map = {
        r['page_id']: (r['in_degree'], r['out_degree'])
        for r in PageRankResult.objects.filter(crawl_run=crawl_run, page_id__in=visible_adj_ids)
        .values('page_id', 'in_degree', 'out_degree')
    }
    neighbors_by_src: dict[int, list[dict]] = {pid: [] for pid in visible_adj_ids}
    seen_pairs: set[tuple[int, int]] = set()
    if visible_adj_ids:
        for src_id, tgt_id, tgt_title, tgt_url in (
            PageLink.objects.filter(
                crawl_run=crawl_run,
                source_page_id__in=visible_adj_ids,
                is_internal=True,
                target_page__isnull=False,
            )
            .exclude(target_page_id=F('source_page_id'))
            .order_by('target_page_id')
            .values_list('source_page_id', 'target_page_id', 'target_page__title', 'target_page__canonical_url')
        ):
            if (src_id, tgt_id) in seen_pairs:
                continue
            seen_pairs.add((src_id, tgt_id))
            neighbors_by_src[src_id].append(
                {'id': tgt_id, 'title': tgt_title or tgt_url, 'url': tgt_url}
            )

    adj_page_obj.object_list = [
        {
            'page_id': p.id,
            'title': adj_label_map.get(p.id) or p.canonical_url,
            'url': p.canonical_url,
            'in_degree': deg_map.get(p.id, (0, 0))[0],
            'out_degree': deg_map.get(p.id, (len(neighbors_by_src[p.id]), len(neighbors_by_src[p.id])))[1],
            'neighbors': neighbors_by_src[p.id][:8],
            'extra_neighbors': max(len(neighbors_by_src[p.id]) - 8, 0),
        }
        for p in visible_adj_pages
    ]

    # Top-5 induced subgraph worked example + Top-20 directed link graph payload.
    sub_nodes = [r.page_id for r in top_results[:5]]
    sub_edges = set()
    if sub_nodes:
        sub_edges = set(
            PageLink.objects.filter(
                crawl_run=crawl_run,
                source_page_id__in=sub_nodes,
                target_page_id__in=sub_nodes,
                is_internal=True,
            )
            .exclude(target_page_id=F('source_page_id'))
            .values_list('source_page_id', 'target_page_id')
        )

    def _iter_calc_str(target, node_list, out_map, prev_scores, d_val):
        n_count = len(node_list)
        base = round((1.0 - d_val) / n_count, 4)
        terms = [
            f"{prev_scores[v]:.4g}/{len(out_map[v])}"
            for v in node_list
            if target in out_map[v]
        ]
        dangling = sum(prev_scores[v] for v in node_list if not out_map[v])
        if dangling > 0:
            terms.append(f"dangling({dangling:.4g}/{n_count})")
        sum_expr = ' + '.join(terms) if terms else '0'
        res = (1.0 - d_val) / n_count + d_val * (
            sum(prev_scores[v] / len(out_map[v]) for v in node_list if target in out_map[v])
            + dangling / n_count
        )
        return f"{base} + {d_val:.2f} * ({sum_expr}) = {round(res, 6)}"

    worked_example = None
    if len(sub_nodes) >= 2:
        sub_n = len(sub_nodes)
        d = stored_damping
        sub_out = {u: [v for (src, v) in sub_edges if src == u] for u in sub_nodes}
        pr_iter = [{u: 1.0 / sub_n for u in sub_nodes}]
        for _ in range(2):
            prev = pr_iter[-1]
            dangling_sum = sum(prev[u] for u in sub_nodes if not sub_out[u])
            nxt = {}
            for u in sub_nodes:
                incoming_sum = sum(prev[v] / len(sub_out[v]) for v in sub_nodes if u in sub_out[v])
                nxt[u] = (1.0 - d) / sub_n + d * (incoming_sum + dangling_sum / sub_n)
            pr_iter.append(nxt)
        worked_example = {
            'damping': f"{d:.2f}",
            'n': sub_n,
            'rows': [
                {
                    'label': (top_label_map.get(u) or str(u))[:42],
                    'out_count': len(sub_out[u]),
                    'iter0': round(pr_iter[0][u], 6),
                    'iter1': round(pr_iter[1][u], 6),
                    'iter2': round(pr_iter[2][u], 6),
                    'iter1_calc': _iter_calc_str(u, sub_nodes, sub_out, pr_iter[0], d),
                    'iter2_calc': _iter_calc_str(u, sub_nodes, sub_out, pr_iter[1], d),
                }
                for u in sub_nodes
            ],
        }

    # Fixed 4-node textbook example (A -> B, C; B -> C; C -> A; D -> C).
    fixed_nodes = ['A', 'B', 'C', 'D']
    fixed_out = {'A': ['B', 'C'], 'B': ['C'], 'C': ['A'], 'D': ['C']}
    fixed_d = 0.85
    fixed_iters = [{n: 0.25 for n in fixed_nodes}]
    for _ in range(2):
        prev = fixed_iters[-1]
        nxt = {}
        for u in fixed_nodes:
            inc = sum(prev[v] / len(fixed_out[v]) for v in fixed_nodes if u in fixed_out[v])
            nxt[u] = (1.0 - fixed_d) / 4.0 + fixed_d * inc
        fixed_iters.append(nxt)
    fixed_worked_example = [
        {
            'node': n,
            'targets': ', '.join(fixed_out[n]),
            'out_count': len(fixed_out[n]),
            'iter0': round(fixed_iters[0][n], 6),
            'iter1': round(fixed_iters[1][n], 6),
            'iter2': round(fixed_iters[2][n], 6),
            'iter1_calc': _iter_calc_str(n, fixed_nodes, fixed_out, fixed_iters[0], fixed_d),
            'iter2_calc': _iter_calc_str(n, fixed_nodes, fixed_out, fixed_iters[1], fixed_d),
        }
        for n in fixed_nodes
    ]

    graph_n_raw = (request.GET.get('graph_n') or '20').strip().lower()
    if graph_n_raw not in ('5', '10', '20', 'all'):
        graph_n_raw = '20'
    graph_limit = 100 if graph_n_raw == 'all' else int(graph_n_raw)

    if graph_limit <= 20:
        graph_results = top_results[:graph_limit]
        graph_label_map = top_label_map
    else:
        graph_results = list(
            PageRankResult.objects.filter(crawl_run=crawl_run)
            .select_related('page')
            .only(
                'id', 'page_id', 'pagerank_score', 'in_degree',
                'page__id', 'page__title', 'page__canonical_url',
            )
            .order_by('-pagerank_score', '-in_degree', 'page_id')[:graph_limit]
        )
        graph_label_map = build_page_label_map([r.page for r in graph_results])

    graph_ids = [r.page_id for r in graph_results]
    link_graph_nodes = [
        {
            'id': r.page_id,
            'label': (
                extract_url_path(r.page.canonical_url)
                if (r.page.title or '') and (graph_label_map.get(r.page_id) or '').startswith((r.page.title or '').strip()) and graph_label_map.get(r.page_id) != (r.page.title or '').strip()
                else (graph_label_map.get(r.page_id) or r.page.canonical_url)
            )[:24],
            'score': round(float(r.pagerank_score), 4),
            'in_degree': r.in_degree,
        }
        for r in graph_results
    ]
    edge_cap = 250 if graph_n_raw == 'all' else 80
    link_graph_edges = []
    if graph_ids:
        for u, v in (
            PageLink.objects.filter(
                crawl_run=crawl_run,
                source_page_id__in=graph_ids,
                target_page_id__in=graph_ids,
                is_internal=True,
            )
            .exclude(target_page_id=F('source_page_id'))
            .values_list('source_page_id', 'target_page_id')
            .distinct()[:edge_cap]
        ):
            link_graph_edges.append({'from': u, 'to': v})

    return render(
        request,
        'pagerank/pagerank.html',
        {
            'crawl_run': crawl_run,
            'crawl_runs': crawl_runs,
            'results': pr_page_obj,
            'top_result': top_results[0] if top_results else None,
            'top_indegree': top_indegree,
            'total_nodes': total_nodes,
            'total_edges': total_edges,
            'adjacency_list': adj_page_obj,
            'worked_example': worked_example,
            'fixed_worked_example': fixed_worked_example,
            'link_graph_data': {'nodes': link_graph_nodes, 'edges': link_graph_edges},
            'graph_n': graph_n_raw,
            'pagerank_chart_data': {
                'labels': chart_labels,
                'scores': chart_pr,
                'in_degrees': chart_indegree,
            },
            'damping': f"{stored_damping:.2f}",
        },
    )


@login_required
@require_POST
def run_pagerank_view(request, crawl_run_id):
    """Execute iterative PageRank on the specified CrawlRun and persist results."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    try:
        damping = float(request.POST.get('damping', str(DAMPING_DEFAULT)))
    except ValueError:
        damping = DAMPING_DEFAULT

    if not (DAMPING_MIN <= damping <= DAMPING_MAX):
        messages.error(request, f"Damping factor must be between {DAMPING_MIN:.2f} and {DAMPING_MAX:.2f}.")
        return redirect('pagerank:detail', crawl_run_id=crawl_run.id)

    try:
        summary = calculate_and_save_pagerank(crawl_run, damping=damping)
        messages.success(
            request,
            f"PageRank calculated for Crawl #{crawl_run.id}: {summary.total_nodes} nodes, "
            f"{summary.total_edges} directed edges, converged in {summary.iterations} iterations (d={damping:.2f}).",
        )
    except Exception as exc:
        logger.exception("PageRank calculation failed for Crawl #%s", crawl_run.id)
        messages.warning(request, f"PageRank calculation failed for Crawl #{crawl_run.id}: {exc}")
    return redirect('pagerank:detail', crawl_run_id=crawl_run.id)


@login_required
def export_pagerank_csv_view(request, crawl_run_id):
    """Stream PageRank rankings for a CrawlRun as formula-safe CSV."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    rows = (
        PageRankResult.objects.filter(crawl_run=crawl_run)
        .select_related('page')
        .order_by('-pagerank_score', '-in_degree')
        .values_list('page_id', 'page__title', 'page__canonical_url', 'pagerank_score', 'in_degree', 'out_degree', 'damping_factor')
        .iterator(chunk_size=2000)
    )
    return stream_csv_response(
        f'crawl_{crawl_run.id}_pagerank.csv',
        ['page_id', 'title', 'canonical_url', 'pagerank_score', 'in_degree', 'out_degree', 'damping_factor'],
        rows,
    )


@login_required
def export_adjacency_csv_view(request, crawl_run_id):
    """Stream directed internal adjacency edges for a CrawlRun as formula-safe CSV."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    rows = (
        PageLink.objects.filter(
            crawl_run=crawl_run,
            is_internal=True,
            target_page__isnull=False,
        )
        .exclude(target_page_id=F('source_page_id'))
        .select_related('source_page', 'target_page')
        .order_by('source_page_id', 'target_page_id')
        .values_list(
            'source_page_id',
            'source_page__title',
            'source_page__canonical_url',
            'target_page_id',
            'target_page__title',
            'target_page__canonical_url',
        )
        .distinct()
        .iterator(chunk_size=2000)
    )
    return stream_csv_response(
        f'crawl_{crawl_run.id}_adjacency_list.csv',
        ['source_page_id', 'source_title', 'source_url', 'target_page_id', 'target_title', 'target_url'],
        rows,
    )


@login_required
def pagerank_neighbors_view(request, crawl_run_id, page_id):
    """Return all unique outgoing internal neighbors for a single page as JSON."""
    crawl_run = get_object_or_404(CrawlRun, pk=crawl_run_id)
    page = get_object_or_404(WebPage, pk=page_id, crawl_run=crawl_run)
    neighbors = []
    seen = set()
    for tgt_id, tgt_title, tgt_url in (
        PageLink.objects.filter(
            crawl_run=crawl_run,
            source_page=page,
            is_internal=True,
            target_page__isnull=False,
        )
        .exclude(target_page_id=F('source_page_id'))
        .order_by('target_page_id')
        .values_list('target_page_id', 'target_page__title', 'target_page__canonical_url')
    ):
        if tgt_id in seen:
            continue
        seen.add(tgt_id)
        neighbors.append({'id': tgt_id, 'title': tgt_title or tgt_url, 'url': tgt_url})
    return JsonResponse({'page_id': page_id, 'neighbors': neighbors})
