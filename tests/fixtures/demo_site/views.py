from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.urls import reverse

from .pages_data import DEMO_PAGES


def _render_demo_page(request, page_key: str):
    page = DEMO_PAGES.get(page_key)
    if not page:
        raise Http404("Demo page not found")

    # Emit only the page's intentional directed links so BFS depth and PageRank topology remain distinct.
    related_links = [
        {
            'url': reverse(DEMO_PAGES[target_key]['url_name']),
            'label': label,
        }
        for target_key, label in page['links']
    ]

    return render(
        request,
        'demo_site/page.html',
        {
            'page': page,
            'related_links': related_links,
        },
    )


def demo_page_view(request, page_key='home'):
    return _render_demo_page(request, page_key)


def demo_robots_txt(request):
    content = (
        "User-agent: *\n"
        "Disallow: /demo/private/\n"
        "Allow: /demo/\n"
    )
    return HttpResponse(content, content_type="text/plain")


def demo_private_page(request):
    return HttpResponse(
        "<html><head><title>Private Admin Note</title></head><body><h1>Restricted Demo Page</h1></body></html>",
        content_type="text/html",
    )
