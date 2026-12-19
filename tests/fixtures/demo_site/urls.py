from django.urls import path

from . import views

urlpatterns = [
    path('', views.demo_page_view, {'page_key': 'home'}, name='demo_home'),
    path('about/', views.demo_page_view, {'page_key': 'about'}, name='demo_about'),
    path('courses/', views.demo_page_view, {'page_key': 'courses'}, name='demo_courses'),
    path('courses/mca/', views.demo_page_view, {'page_key': 'mca'}, name='demo_mca'),
    path('courses/bca/', views.demo_page_view, {'page_key': 'bca'}, name='demo_bca'),
    path('admissions/', views.demo_page_view, {'page_key': 'admissions'}, name='demo_admissions'),
    path('faculty/', views.demo_page_view, {'page_key': 'faculty'}, name='demo_faculty'),
    path('research/', views.demo_page_view, {'page_key': 'research'}, name='demo_research'),
    path('library/', views.demo_page_view, {'page_key': 'library'}, name='demo_library'),
    path('placements/', views.demo_page_view, {'page_key': 'placements'}, name='demo_placements'),
    path('events/', views.demo_page_view, {'page_key': 'events'}, name='demo_events'),
    path('contact/', views.demo_page_view, {'page_key': 'contact'}, name='demo_contact'),
    path('robots.txt', views.demo_robots_txt, name='demo_robots'),
    path('private/', views.demo_private_page, name='demo_private'),
]
