from django.urls import path
from . import views

app_name = 'materials'

urlpatterns = [
    path('purchases/', views.material_purchase_list, name='purchase_list'),
    path('purchases/add/', views.material_purchase_create, name='purchase_create'),
    path('stock/', views.stock_list, name='stock_list'),
    path('suppliers/', views.supplier_list, name='supplier_list'),
    path('suppliers/add/', views.supplier_create, name='supplier_create'),
]
