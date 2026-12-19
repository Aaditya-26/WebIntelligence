from django.urls import include, path

from config.urls import urlpatterns as base_urlpatterns

# Expose the local 12-page test site only during automated tests.
urlpatterns = list(base_urlpatterns) + [
    path('demo/', include('tests.fixtures.demo_site.urls')),
]
