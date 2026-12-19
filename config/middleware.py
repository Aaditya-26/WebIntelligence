class NoCacheDynamicMiddleware:
    """Prevent browsers from caching dynamic HTML pages or stale auth states."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        content_type = response.get('Content-Type', '')
        if not request.path.startswith('/static/') and ('text/html' in content_type or response.status_code in (301, 302)):
            response['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
            response['Pragma'] = 'no-cache'
            response['Expires'] = '0'
        return response
