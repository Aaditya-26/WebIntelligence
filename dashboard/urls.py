from django.urls import path

from . import views

app_name = 'dashboard'

urlpatterns = [
    path('', views.dashboard_index_view, name='index'),
    path('<int:crawl_run_id>/', views.dashboard_detail_view, name='detail'),
    path('<int:crawl_run_id>/ledger/', views.crawl_ledger_view, name='crawl_ledger'),
    path('<int:crawl_run_id>/run-all/', views.run_all_analytics_view, name='run_all'),
]
