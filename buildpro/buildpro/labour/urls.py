from django.urls import path
from . import views

app_name = 'labour'

urlpatterns = [
    path('workers/', views.worker_list, name='worker_list'),
    path('workers/add/', views.worker_create, name='worker_create'),
    path('workers/<int:pk>/edit/', views.worker_edit, name='worker_edit'),
    path('attendance/', views.attendance_list, name='attendance_list'),
    path('attendance/add/', views.attendance_create, name='attendance_create'),
]
