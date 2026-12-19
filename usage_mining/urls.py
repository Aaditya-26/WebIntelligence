from django.urls import path

from . import views

app_name = 'usage_mining'

urlpatterns = [
    path('', views.usage_index_view, name='index'),
    path('<int:crawl_run_id>/', views.usage_detail_view, name='detail'),
    path('<int:crawl_run_id>/generate/', views.generate_usage_view, name='generate'),
    path('<int:crawl_run_id>/upload/', views.upload_usage_logs_view, name='upload'),
    path('<int:crawl_run_id>/sample-csv/', views.download_sample_csv_view, name='sample_csv'),
    path('<int:crawl_run_id>/export-pages/', views.export_usage_pages_csv_view, name='export_pages_csv'),
    path('<int:crawl_run_id>/export-transitions/', views.export_usage_transitions_csv_view, name='export_transitions_csv'),
    path('<int:crawl_run_id>/export-sequences/', views.export_usage_sequences_csv_view, name='export_sequences_csv'),
    path('<int:crawl_run_id>/export-sessions/', views.export_usage_sessions_csv_view, name='export_sessions_csv'),
]
