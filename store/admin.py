"""Django built-in admin registrations for NEWAME Bazaar."""

from django.contrib import admin
from .models import (
    Advertisement,
    Category,
    InfoPage,
    Order,
    OrderItem,
    OrderStatusHistory,
    PaymentTransaction,
    Product,
    ProductImage,
    StoreSettings,
)


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "category",
        "selling_price",
        "availability",
        "stock_quantity",
        "is_featured",
        "is_active",
        "total_landed_cost",
        "estimated_profit",
    )
    list_filter = ("category", "availability", "is_featured", "is_new_arrival", "is_trending", "is_active")
    search_fields = ("name", "description")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [ProductImageInline]


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "display_order")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Advertisement)
class AdvertisementAdmin(admin.ModelAdmin):
    list_display = ("title", "linked_product", "expiry_date", "is_featured_homepage", "is_active")
    list_filter = ("is_active", "is_featured_homepage")


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product_name", "unit_price", "quantity", "line_total", "availability_snapshot")


class OrderStatusHistoryInline(admin.TabularInline):
    model = OrderStatusHistory
    extra = 0
    readonly_fields = ("status", "note", "updated_by", "created_at")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("order_number", "full_name", "phone_number", "total_amount", "amount_paid", "payment_status", "status", "created_at")
    list_filter = ("status", "payment_status", "fulfillment_method")
    search_fields = ("order_number", "full_name", "phone_number")
    inlines = [OrderItemInline, OrderStatusHistoryInline]


@admin.register(PaymentTransaction)
class PaymentTransactionAdmin(admin.ModelAdmin):
    list_display = ("tx_ref", "order", "gateway", "payment_method", "amount", "status", "is_verified", "created_at")
    list_filter = ("gateway", "status", "is_verified")
    search_fields = ("tx_ref", "gateway_reference", "manual_reference", "order__order_number")


@admin.register(StoreSettings)
class StoreSettingsAdmin(admin.ModelAdmin):
    list_display = ("business_name", "location", "whatsapp_number", "delivery_fee_mode")


@admin.register(InfoPage)
class InfoPageAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "updated_at")
