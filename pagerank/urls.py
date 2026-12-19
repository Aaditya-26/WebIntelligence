from django.urls import path

from . import views

app_name = 'pagerank'

urlpatterns = [
    path('', views.pagerank_index_view, name='index'),
    path('<int:crawl_run_id>/', views.pagerank_detail_view, name='detail'),
    path('<int:crawl_run_id>/run/', views.run_pagerank_view, name='run'),
    path('<int:crawl_run_id>/export/', views.export_pagerank_csv_view, name='export_csv'),
    path('<int:crawl_run_id>/export-adjacency/', views.export_adjacency_csv_view, name='export_adjacency_csv'),
    path('<int:crawl_run_id>/neighbors/<int:page_id>/', views.pagerank_neighbors_view, name='neighbors_json'),
]
