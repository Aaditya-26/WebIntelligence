from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.shortcuts import redirect
from django.urls import include, path

admin.site.site_header = 'Web Intelligence Platform · DB Console'
admin.site.site_title = 'Web Intelligence DB Admin'
admin.site.index_title = 'MySQL Database Tables & User Management'

urlpatterns = [
    path('', lambda request: redirect('dashboard:index'), name='home'),
    path('admin/', admin.site.urls),
    path('accounts/login/', auth_views.LoginView.as_view(redirect_authenticated_user=True), name='login'),
    path('accounts/', include('django.contrib.auth.urls')),
    path('dashboard/', include('dashboard.urls')),
    path('websites/', include('websites.urls')),
    path('pagerank/', include('pagerank.urls')),
    path('usage/', include('usage_mining.urls')),
    path('text-mining/', include('text_mining.urls')),
    path('guide/', include('guide.urls')),
]
