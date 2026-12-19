from django.urls import path

from . import views

app_name = 'guide'

urlpatterns = [
    path('', views.guide_index_view, name='index'),
    path('print-all/', views.guide_print_all_view, name='print_all'),
    path('<slug:slug>/', views.guide_section_view, name='section'),
]
