from django.urls import path
from . import views

app_name = 'accounts'

urlpatterns = [
    path('login/', views.BuildProLoginView.as_view(), name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('profile/', views.profile_view, name='profile'),
    path('users/', views.user_list, name='user_list'),
    path('users/create/', views.user_create, name='user_create'),
    path('users/<int:pk>/toggle-active/', views.user_toggle_active, name='user_toggle_active'),
    path('audit-log/', views.audit_log_view, name='audit_log'),
]
