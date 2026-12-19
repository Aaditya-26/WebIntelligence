from django.urls import path

from . import views

app_name = 'websites'

urlpatterns = [
    path('', views.website_input_view, name='website_input'),
    path('<int:website_id>/edit/', views.edit_website_view, name='edit_website'),
    path('<int:website_id>/crawl/', views.start_crawl_view, name='start_crawl'),
    path('<int:website_id>/delete/', views.delete_website_view, name='delete_website'),
    path('crawls/<int:crawl_run_id>/', views.crawl_results_view, name='crawl_results'),
    path('crawls/<int:crawl_run_id>/status/', views.crawl_status_view, name='crawl_status'),
    path('crawls/<int:crawl_run_id>/export-pages/', views.export_pages_csv_view, name='export_pages'),
    path('crawls/<int:crawl_run_id>/export-links/', views.export_links_csv_view, name='export_links'),
]
