"""Public storefront URL patterns for NEWAME Bazaar."""

from django.urls import path
from . import views

app_name = "store"

urlpatterns = [
    path("", views.home, name="home"),
    path("products/", views.product_list, name="product_list"),
    path("products/<slug:slug>/", views.product_detail, name="product_detail"),
    path("cart/", views.cart_detail, name="cart_detail"),
    path("cart/add/<int:product_id>/", views.cart_add, name="cart_add"),
    path("cart/update/<int:product_id>/", views.cart_update, name="cart_update"),
    path("cart/remove/<int:product_id>/", views.cart_remove, name="cart_remove"),
    path("checkout/", views.checkout, name="checkout"),
    path("orders/<str:order_number>/pay/", views.order_payment, name="order_payment"),
    path("orders/<str:order_number>/pay/paychangu/", views.paychangu_initiate, name="paychangu_initiate"),
    path("orders/<str:order_number>/pay/manual/", views.manual_payment_submit, name="manual_payment_submit"),
    path("orders/<str:order_number>/confirmation/", views.order_confirmation, name="order_confirmation"),
    path("payments/setup-status/", views.payment_setup_info, name="payment_setup_info"),
    path("payments/paychangu/return/", views.paychangu_return, name="paychangu_return"),
    path("payments/paychangu/webhook/", views.paychangu_webhook, name="paychangu_webhook"),
    path("track-order/", views.order_track, name="order_track"),
    path("info/<slug:slug>/", views.info_page, name="info_page"),
    # PWA endpoints
    path("manifest.json", views.pwa_manifest, name="pwa_manifest"),
    path("sw.js", views.pwa_service_worker, name="pwa_sw"),
    path("offline/", views.offline_page, name="offline"),
]
