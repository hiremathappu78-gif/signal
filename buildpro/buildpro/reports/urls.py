from django.urls import path
from . import views

app_name = 'reports'

urlpatterns = [
    path('', views.report_hub, name='hub'),
    path('<str:report_key>/', views.report_view, name='view'),
    path('<str:report_key>/export/csv/', views.report_export_csv, name='export_csv'),
]
