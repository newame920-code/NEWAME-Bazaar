"""Administrator dashboard URL patterns for NEWAME Bazaar."""

from django.urls import path
from . import views_dashboard

app_name = "dashboard"

urlpatterns = [
    path("login/", views_dashboard.dashboard_login, name="login"),
    path("logout/", views_dashboard.dashboard_logout, name="logout"),
    path("", views_dashboard.dashboard_index, name="index"),
    # Products
    path("products/", views_dashboard.product_list, name="product_list"),
    path("products/new/", views_dashboard.product_create, name="product_create"),
    path("products/<int:pk>/edit/", views_dashboard.product_edit, name="product_edit"),
    path("products/<int:pk>/delete/", views_dashboard.product_delete, name="product_delete"),
    # Orders
    path("orders/", views_dashboard.order_list, name="order_list"),
    path("orders/<str:order_number>/", views_dashboard.order_detail, name="order_detail"),
    path("orders/<str:order_number>/status/", views_dashboard.order_update_status, name="order_update_status"),
    path("orders/<str:order_number>/delivery-fee/", views_dashboard.order_update_delivery_fee, name="order_update_delivery_fee"),
    path("orders/<str:order_number>/cancel/", views_dashboard.order_cancel, name="order_cancel"),
    path("payments/<int:tx_id>/confirm-manual/", views_dashboard.confirm_manual_payment, name="confirm_manual_payment"),
    path("payments/<int:tx_id>/reject-manual/", views_dashboard.reject_manual_payment, name="reject_manual_payment"),
    # Advertisements
    path("adverts/", views_dashboard.advert_list, name="advert_list"),
    path("adverts/new/", views_dashboard.advert_create, name="advert_create"),
    path("adverts/<int:pk>/edit/", views_dashboard.advert_edit, name="advert_edit"),
    path("adverts/<int:pk>/delete/", views_dashboard.advert_delete, name="advert_delete"),
    # Settings & Pages
    path("settings/", views_dashboard.store_settings_view, name="settings"),
    path("pages/", views_dashboard.pages_list, name="pages_list"),
    path("pages/<int:pk>/edit/", views_dashboard.page_edit, name="page_edit"),
]
