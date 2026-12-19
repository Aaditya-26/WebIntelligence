from urllib.parse import urlencode

from django.core.paginator import Paginator

PAGE_SIZE_CHOICES = ('10', '30', '50', 'all')


def paginate_items(
    request,
    items,
    param_name='page',
    size_param='per_page',
    default_size=10,
    size_choices=PAGE_SIZE_CHOICES,
):
    """Paginate a list or queryset with user-selectable page sizes."""
    normalized_choices = tuple(str(c).lower() for c in size_choices)
    raw_size = (request.GET.get(size_param) or str(default_size)).strip().lower()
    selected_size = raw_size if raw_size in normalized_choices else str(default_size)

    if selected_size == 'all':
        if hasattr(items, 'count') and callable(items.count) and not isinstance(items, (list, tuple)):
            total_count = items.count()
        else:
            total_count = len(items)
        per_page = max(total_count, 1)
    else:
        per_page = int(selected_size)

    page_obj = Paginator(items, per_page).get_page(request.GET.get(param_name))

    query_params = request.GET.copy()
    query_params.pop(param_name, None)
    extra_query = urlencode(query_params, doseq=True)

    size_params = query_params.copy()
    size_params.pop(size_param, None)
    size_base_query = urlencode(size_params, doseq=True)

    page_obj.param_name = param_name
    page_obj.size_param = size_param
    page_obj.selected_size = selected_size
    page_obj.extra_query = extra_query
    page_obj.size_base_query = size_base_query
    page_obj.size_choices = normalized_choices
    page_obj.elided_page_range = list(
        page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=2, on_ends=1)
    )
    page_obj.ellipsis = page_obj.paginator.ELLIPSIS
    return page_obj
