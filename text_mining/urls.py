from django.urls import path

from . import views

app_name = 'text_mining'

urlpatterns = [
    path('', views.text_index_view, name='index'),
    path('<int:crawl_run_id>/', views.text_detail_view, name='detail'),
    path('<int:crawl_run_id>/run/', views.run_text_mining_view, name='run'),
    path('<int:crawl_run_id>/export-topics/', views.export_topics_csv_view, name='export_topics_csv'),
    path('<int:crawl_run_id>/export-keywords/', views.export_keywords_csv_view, name='export_keywords_csv'),
]
