__all__ = [
    'PageRankSummary',
    'build_hyperlink_graph',
    'calculate_and_save_pagerank',
    'compute_iterative_pagerank',
    'get_adjacency_list',
]


# Lazy __getattr__ avoids AppRegistryNotReady because Django imports pagerank before models load.
def __getattr__(name):
    if name in ('PageRankSummary', 'calculate_and_save_pagerank', 'compute_iterative_pagerank'):
        from . import algorithm
        return getattr(algorithm, name)
    if name in ('build_hyperlink_graph', 'get_adjacency_list'):
        from . import graph_builder
        return getattr(graph_builder, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
