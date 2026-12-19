__all__ = [
    'TextMiningSummary',
    'analyze_and_save_text_mining',
    'get_crawl_text_report',
]


# Lazy __getattr__ avoids AppRegistryNotReady because Django imports text_mining before models load.
def __getattr__(name):
    if name in __all__:
        from . import analyzer
        return getattr(analyzer, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
