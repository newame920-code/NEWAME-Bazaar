"""Secure administrator dashboard views for NEWAME Bazaar."""

from decimal import Decimal
from functools import wraps

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    AdvertisementForm,
    InfoPageForm,
    OrderDeliveryFeeForm,
    OrderStatusUpdateForm,
    ProductForm,
    ProductImageFormSet,
    StoreSettingsForm,
)
from .models import (
    Advertisement,
    InfoPage,
    Order,
    PaymentTransaction,
    Product,
    StoreSettings,
)
from .services import paychangu as paychangu_service


def staff_required(view_func):
    """Restrict dashboard access strictly to authenticated staff/admin users."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_staff:
            messages.warning(request, "Please sign in with an administrator account to access the dashboard.")
            return redirect("dashboard:login")
        return view_func(request, *args, **kwargs)

    return _wrapped


def dashboard_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect("dashboard:index")

    form = AuthenticationForm(request, data=request.POST or None)
    for field in form.fields.values():
        field.widget.attrs["class"] = "form-control"

    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        if not user.is_staff:
            messages.error(request, "This account does not have administrator permissions.")
        else:
            login(request, user)
            messages.success(request, f"Welcome back, {user.username}!")
            return redirect("dashboard:index")

    return render(request, "dashboard/login.html", {"form": form})


@require_POST
def dashboard_logout(request):
    logout(request)
    messages.info(request, "You have been signed out of the admin dashboard.")
    return redirect("store:home")


@staff_required
def dashboard_index(request):
    """Overview stats: NEVER counts unpaid or unverified transactions as revenue."""
    total_products = Product.objects.count()
    total_orders = Order.objects.count()
    pending_orders = Order.objects.exclude(
        status__in=[Order.STATUS_DELIVERED, Order.STATUS_CANCELLED]
    ).count()
    paid_orders = Order.objects.filter(
        payment_status__in=[Order.PAY_PAID, Order.PAY_PARTIAL]
    ).count()
    unpaid_orders = Order.objects.exclude(status=Order.STATUS_CANCELLED).filter(
        amount_paid=Decimal("0.00")
    ).count()

    # ONLY count verified successful payments as revenue
    verified_agg = PaymentTransaction.objects.filter(
        is_verified=True,
        status=PaymentTransaction.STATUS_SUCCESSFUL,
    ).aggregate(total=Sum("amount"))
    total_verified_sales = verified_agg["total"] or Decimal("0.00")

    pending_manual_txs = (
        PaymentTransaction.objects.filter(
            gateway=PaymentTransaction.GATEWAY_MANUAL,
            status=PaymentTransaction.STATUS_PENDING_VERIFICATION,
            is_verified=False,
        )
        .select_related("order")
        .order_by("-created_at")[:10]
    )
    recent_orders = Order.objects.order_by("-created_at")[:10]
    paychangu_config = paychangu_service.get_config_status()

    return render(
        request,
        "dashboard/index.html",
        {
            "total_products": total_products,
            "total_orders": total_orders,
            "pending_orders": pending_orders,
            "paid_orders": paid_orders,
            "unpaid_orders": unpaid_orders,
            "total_verified_sales": total_verified_sales,
            "pending_manual_txs": pending_manual_txs,
            "recent_orders": recent_orders,
            "paychangu_config": paychangu_config,
        },
    )


# --- Products CRUD & Profit View ---

@staff_required
def product_list(request):
    q = request.GET.get("q", "").strip()
    products = Product.objects.select_related("category").order_by("-created_at")
    if q:
        products = products.filter(name__icontains=q)
    return render(request, "dashboard/product_list.html", {"products": products, "q": q})


@staff_required
def product_create(request):
    if request.method == "POST":
        form = ProductForm(request.POST, request.FILES)
        formset = ProductImageFormSet(request.POST, request.FILES)
        if form.is_valid() and formset.is_valid():
            product = form.save()
            formset.instance = product
            formset.save()
            messages.success(request, f"Product '{product.name}' created successfully.")
            return redirect("dashboard:product_list")
    else:
        form = ProductForm()
        formset = ProductImageFormSet()

    return render(
        request,
        "dashboard/product_form.html",
        {"form": form, "formset": formset, "is_edit": False},
    )


@staff_required
def product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if request.method == "POST":
        form = ProductForm(request.POST, request.FILES, instance=product)
        formset = ProductImageFormSet(request.POST, request.FILES, instance=product)
        if form.is_valid() and formset.is_valid():
            product = form.save()
            formset.save()
            messages.success(request, f"Product '{product.name}' updated.")
            return redirect("dashboard:product_list")
    else:
        form = ProductForm(instance=product)
        formset = ProductImageFormSet(instance=product)

    return render(
        request,
        "dashboard/product_form.html",
        {"form": form, "formset": formset, "product": product, "is_edit": True},
    )


@staff_required
@require_POST
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    name = product.name
    try:
        product.delete()
        messages.success(request, f"Product '{name}' deleted.")
    except Exception:
        product.is_active = False
        product.save(update_fields=["is_active", "updated_at"])
        messages.warning(
            request,
            f"Product '{name}' is linked to existing orders so it was archived (hidden) instead of deleted.",
        )
    return redirect("dashboard:product_list")


# --- Orders Management ---

@staff_required
def order_list(request):
    status_filter = request.GET.get("status", "").strip()
    payment_filter = request.GET.get("payment_status", "").strip()
    q = request.GET.get("q", "").strip()

    orders = Order.objects.all().order_by("-created_at")
    if status_filter:
        orders = orders.filter(status=status_filter)
    if payment_filter:
        orders = orders.filter(payment_status=payment_filter)
    if q:
        orders = orders.filter(order_number__icontains=q) | orders.filter(full_name__icontains=q) | orders.filter(phone_number__icontains=q)

    return render(
        request,
        "dashboard/order_list.html",
        {
            "orders": orders,
            "status_choices": Order.STATUS_CHOICES,
            "payment_status_choices": Order.PAYMENT_STATUS_CHOICES,
            "status_filter": status_filter,
            "payment_filter": payment_filter,
            "q": q,
        },
    )


@staff_required
def order_detail(request, order_number):
    order = get_object_or_404(
        Order.objects.prefetch_related("items__product", "payments", "history__updated_by"),
        order_number=order_number,
    )
    status_form = OrderStatusUpdateForm(initial={"status": order.status})
    delivery_form = OrderDeliveryFeeForm(
        initial={
            "delivery_fee": order.delivery_fee,
            "delivery_fee_confirmed": order.delivery_fee_confirmed,
        }
    )
    return render(
        request,
        "dashboard/order_detail.html",
        {
            "order": order,
            "status_form": status_form,
            "delivery_form": delivery_form,
        },
    )


@staff_required
@require_POST
def order_update_status(request, order_number):
    order = get_object_or_404(Order, order_number=order_number)
    form = OrderStatusUpdateForm(request.POST)
    if form.is_valid():
        new_status = form.cleaned_data["status"]
        note = form.cleaned_data.get("note", "").strip()
        order.record_status_change(new_status, note=note, user=request.user)
        messages.success(request, f"Order {order.order_number} updated to '{order.get_status_display()}'.")
    return redirect("dashboard:order_detail", order_number=order.order_number)


@staff_required
@require_POST
def order_update_delivery_fee(request, order_number):
    order = get_object_or_404(Order, order_number=order_number)
    form = OrderDeliveryFeeForm(request.POST)
    if form.is_valid():
        fee = form.cleaned_data["delivery_fee"]
        confirmed = form.cleaned_data.get("delivery_fee_confirmed", True)
        old_fee = order.delivery_fee
        order.delivery_fee = fee
        order.delivery_fee_confirmed = confirmed
        order.total_amount = order.subtotal + fee
        if order.payment_plan == Order.PLAN_FULL:
            order.amount_due_now = order.total_amount
        else:
            # Keep deposit + updated delivery fee
            deposit_sum = sum((i.deposit_amount for i in order.items.all()), Decimal("0.00"))
            order.amount_due_now = deposit_sum + fee
        order.save()
        order.record_status_change(
            order.status,
            note=f"Delivery fee updated from MWK {old_fee:,.2f} to MWK {fee:,.2f} by {request.user.username}.",
            user=request.user,
        )
        messages.success(request, f"Delivery fee updated to MWK {fee:,.2f}.")
    return redirect("dashboard:order_detail", order_number=order.order_number)


@staff_required
@require_POST
def order_cancel(request, order_number):
    order = get_object_or_404(Order, order_number=order_number)
    order.record_status_change(
        Order.STATUS_CANCELLED,
        note=f"Order cancelled by administrator ({request.user.username}).",
        user=request.user,
    )
    messages.warning(request, f"Order {order.order_number} has been cancelled.")
    return redirect("dashboard:order_detail", order_number=order.order_number)


@staff_required
@require_POST
def confirm_manual_payment(request, tx_id):
    """Explicitly confirm that manual payment money arrived in our account."""
    with transaction.atomic():
        tx = get_object_or_404(
            PaymentTransaction.objects.select_for_update().select_related("order"),
            pk=tx_id,
            gateway=PaymentTransaction.GATEWAY_MANUAL,
        )
        order = Order.objects.select_for_update().get(pk=tx.order_id)

        if tx.is_verified:
            messages.info(request, f"Transaction {tx.tx_ref} was already verified.")
            return redirect("dashboard:order_detail", order_number=order.order_number)

        tx.is_verified = True
        tx.status = PaymentTransaction.STATUS_SUCCESSFUL
        tx.verified_by = request.user
        tx.verified_at = timezone.now()
        tx.save()

        order.amount_paid = (order.amount_paid or Decimal("0.00")) + tx.amount
        if order.amount_paid >= order.total_amount:
            order.payment_status = Order.PAY_PAID
        else:
            order.payment_status = Order.PAY_PARTIAL
        order.save(update_fields=["amount_paid", "payment_status", "updated_at"])

        order.record_status_change(
            Order.STATUS_PAID,
            note=f"Manual payment ({tx.get_payment_method_display()}, ref: {tx.manual_reference}) verified by {request.user.username}.",
            user=request.user,
        )

    messages.success(request, f"Manual payment {tx.tx_ref} confirmed! Order {order.order_number} is now marked Paid.")
    return redirect("dashboard:order_detail", order_number=order.order_number)


@staff_required
@require_POST
def reject_manual_payment(request, tx_id):
    tx = get_object_or_404(
        PaymentTransaction.objects.select_related("order"),
        pk=tx_id,
        gateway=PaymentTransaction.GATEWAY_MANUAL,
    )
    order = tx.order
    if not tx.is_verified:
        tx.status = PaymentTransaction.STATUS_FAILED
        tx.save(update_fields=["status", "updated_at"])
        if order.amount_paid == Decimal("0.00"):
            order.payment_status = Order.PAY_UNPAID
            order.save(update_fields=["payment_status", "updated_at"])
            order.record_status_change(
                Order.STATUS_AWAITING_PAYMENT,
                note=f"Manual payment ({tx.manual_reference}) could not be verified by {request.user.username}.",
                user=request.user,
            )
        messages.warning(request, f"Manual payment {tx.tx_ref} marked as failed/unconfirmed.")
    return redirect("dashboard:order_detail", order_number=order.order_number)


# --- Advertisements CRUD ---

@staff_required
def advert_list(request):
    adverts = Advertisement.objects.select_related("linked_product").order_by("display_order", "-created_at")
    return render(request, "dashboard/advert_list.html", {"adverts": adverts})


@staff_required
def advert_create(request):
    if request.method == "POST":
        form = AdvertisementForm(request.POST, request.FILES)
        if form.is_valid():
            ad = form.save()
            messages.success(request, f"Advertisement '{ad.title}' created.")
            return redirect("dashboard:advert_list")
    else:
        form = AdvertisementForm()
    return render(request, "dashboard/advert_form.html", {"form": form, "is_edit": False})


@staff_required
def advert_edit(request, pk):
    ad = get_object_or_404(Advertisement, pk=pk)
    if request.method == "POST":
        form = AdvertisementForm(request.POST, request.FILES, instance=ad)
        if form.is_valid():
            form.save()
            messages.success(request, f"Advertisement '{ad.title}' updated.")
            return redirect("dashboard:advert_list")
    else:
        form = AdvertisementForm(instance=ad)
    return render(request, "dashboard/advert_form.html", {"form": form, "advert": ad, "is_edit": True})


@staff_required
@require_POST
def advert_delete(request, pk):
    ad = get_object_or_404(Advertisement, pk=pk)
    title = ad.title
    ad.delete()
    messages.success(request, f"Advertisement '{title}' deleted.")
    return redirect("dashboard:advert_list")


# --- Store Settings & Info Pages ---

@staff_required
def store_settings_view(request):
    settings_obj = StoreSettings.get_solo()
    if request.method == "POST":
        form = StoreSettingsForm(request.POST, instance=settings_obj)
        if form.is_valid():
            form.save()
            messages.success(request, "Store settings saved successfully.")
            return redirect("dashboard:settings")
    else:
        form = StoreSettingsForm(instance=settings_obj)

    paychangu_config = paychangu_service.get_config_status()
    return render(
        request,
        "dashboard/settings.html",
        {"form": form, "paychangu_config": paychangu_config},
    )


@staff_required
def pages_list(request):
    pages = InfoPage.objects.all()
    return render(request, "dashboard/pages_list.html", {"pages": pages})


@staff_required
def page_edit(request, pk):
    page = get_object_or_404(InfoPage, pk=pk)
    if request.method == "POST":
        form = InfoPageForm(request.POST, instance=page)
        if form.is_valid():
            form.save()
            messages.success(request, f"Page '{page.title}' updated.")
            return redirect("dashboard:pages_list")
    else:
        form = InfoPageForm(instance=page)
    return render(request, "dashboard/page_form.html", {"form": form, "page": page})
