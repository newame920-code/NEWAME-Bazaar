"""Public storefront, cart, checkout, PayChangu & manual payment, and order tracking views."""

import json
import logging
from decimal import Decimal
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.db.models import F, Q
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .cart import Cart
from .forms import CheckoutForm, ManualPaymentForm, OrderTrackForm
from .models import (
    Advertisement,
    Category,
    InfoPage,
    Order,
    OrderItem,
    OrderStatusHistory,
    PaymentTransaction,
    Product,
    StoreSettings,
    quantize_mwk,
)
from .services import paychangu as paychangu_service

logger = logging.getLogger(__name__)


def _authorize_order_in_session(request, order_number):
    allowed = set(request.session.get("allowed_orders", []))
    allowed.add(order_number)
    request.session["allowed_orders"] = list(allowed)
    request.session.modified = True


def _can_access_order(request, order):
    if request.user.is_authenticated and request.user.is_staff:
        return True
    allowed = set(request.session.get("allowed_orders", []))
    return order.order_number in allowed


def _build_whatsapp_share_url(store_settings, product, request):
    product_url = request.build_absolute_uri(product.get_absolute_url())
    message = (
        f"Hello! Check out {product.name} on NEWAME Bazaar for "
        f"MWK {product.selling_price:,.2f}: {product_url}"
    )
    return f"https://wa.me/?text={quote(message)}"


def _build_whatsapp_order_inquiry_url(store_settings, text):
    digits = store_settings.clean_whatsapp_digits
    if not digits:
        return ""
    return f"https://wa.me/{digits}?text={quote(text)}"


@require_GET
def home(request):
    """Customer homepage showcasing adverts, categories, featured, new arrivals, offers, and trending."""
    active_products = Product.objects.filter(is_active=True).select_related("category")
    adverts = [
        ad
        for ad in Advertisement.objects.filter(is_active=True, is_featured_homepage=True).select_related("linked_product")
        if ad.is_live
    ]

    featured_products = active_products.filter(is_featured=True)[:8]
    new_arrivals = active_products.filter(is_new_arrival=True)[:8]
    if not new_arrivals.exists():
        new_arrivals = active_products.order_by("-created_at")[:8]

    special_offers = active_products.filter(
        original_price__isnull=False,
        original_price__gt=F("selling_price"),
    )[:8]
    trending_products = active_products.filter(is_trending=True)[:8]

    categories = Category.objects.all()

    return render(
        request,
        "store/home.html",
        {
            "adverts": adverts,
            "categories": categories,
            "featured_products": featured_products,
            "new_arrivals": new_arrivals,
            "special_offers": special_offers,
            "trending_products": trending_products,
        },
    )


@require_GET
def product_list(request):
    """Browse, search, filter, and sort products."""
    qs = Product.objects.filter(is_active=True).select_related("category")

    query = request.GET.get("q", "").strip()
    category_slug = request.GET.get("category", "").strip()
    availability = request.GET.get("availability", "").strip()
    filter_flag = request.GET.get("filter", "").strip()
    sort = request.GET.get("sort", "featured").strip()

    selected_category = None
    if category_slug:
        selected_category = Category.objects.filter(slug=category_slug).first()
        if selected_category:
            qs = qs.filter(category=selected_category)

    if query:
        qs = qs.filter(
            Q(name__icontains=query)
            | Q(description__icontains=query)
            | Q(category__name__icontains=query)
        )

    if availability in dict(Product.AVAILABILITY_CHOICES):
        qs = qs.filter(availability=availability)

    if filter_flag == "offers":
        qs = qs.filter(original_price__isnull=False, original_price__gt=F("selling_price"))
    elif filter_flag == "new":
        qs = qs.filter(is_new_arrival=True)
    elif filter_flag == "trending":
        qs = qs.filter(is_trending=True)
    elif filter_flag == "featured":
        qs = qs.filter(is_featured=True)

    if sort == "price_asc":
        qs = qs.order_by("selling_price", "-created_at")
    elif sort == "price_desc":
        qs = qs.order_by("-selling_price", "-created_at")
    elif sort == "newest":
        qs = qs.order_by("-created_at")
    else:
        qs = qs.order_by("-is_featured", "-created_at")

    return render(
        request,
        "store/product_list.html",
        {
            "products": qs,
            "selected_category": selected_category,
            "query": query,
            "availability": availability,
            "filter_flag": filter_flag,
            "sort": sort,
        },
    )


@require_GET
def product_detail(request, slug):
    """Product detail page with image gallery, pre-order info, add-to-cart, and social share."""
    product = get_object_or_404(Product.objects.select_related("category"), slug=slug, is_active=True)
    gallery_images = product.images.all()
    store_settings = StoreSettings.get_solo()

    related_products = (
        Product.objects.filter(is_active=True, category=product.category)
        .exclude(pk=product.pk)[:4]
    )

    product_url = request.build_absolute_uri(product.get_absolute_url())
    share_whatsapp_url = _build_whatsapp_share_url(store_settings, product, request)
    share_facebook_url = f"https://www.facebook.com/sharer/sharer.php?u={quote(product_url)}"
    ask_whatsapp_url = _build_whatsapp_order_inquiry_url(
        store_settings,
        f"Hello NEWAME Bazaar, I would like to ask about {product.name} (MWK {product.selling_price:,.2f}): {product_url}",
    )

    unit_deposit = product.get_unit_deposit_amount(store_settings=store_settings)

    return render(
        request,
        "store/product_detail.html",
        {
            "product": product,
            "gallery_images": gallery_images,
            "related_products": related_products,
            "product_url": product_url,
            "share_whatsapp_url": share_whatsapp_url,
            "share_facebook_url": share_facebook_url,
            "ask_whatsapp_url": ask_whatsapp_url,
            "unit_deposit": unit_deposit,
        },
    )


@require_GET
def cart_detail(request):
    """Display shopping cart items and totals."""
    cart = Cart(request)
    summary = cart.get_summary()
    return render(request, "store/cart.html", {"cart_summary": summary})


@require_POST
def cart_add(request, product_id):
    """Add a product to the session shopping cart."""
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    if not product.is_purchasable:
        messages.error(request, f"Sorry, {product.name} is currently out of stock.")
        return redirect(product.get_absolute_url())

    try:
        quantity = int(request.POST.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 1
    quantity = max(1, min(quantity, 99))

    cart = Cart(request)
    cart.add(product=product, quantity=quantity)
    messages.success(request, f"Added {quantity} x {product.name} to your cart.")

    next_url = request.POST.get("next")
    if next_url == "checkout":
        return redirect("store:checkout")
    return redirect("store:cart_detail")


@require_POST
def cart_update(request, product_id):
    """Update product quantity in the cart."""
    product = get_object_or_404(Product, pk=product_id, is_active=True)
    try:
        quantity = int(request.POST.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 1

    cart = Cart(request)
    if quantity <= 0:
        cart.remove(product)
        messages.info(request, f"Removed {product.name} from your cart.")
    else:
        cart.add(product=product, quantity=min(quantity, 99), override_quantity=True)
        messages.success(request, f"Updated quantity for {product.name}.")
    return redirect("store:cart_detail")


@require_POST
def cart_remove(request, product_id):
    """Remove a product from the cart."""
    product = get_object_or_404(Product, pk=product_id)
    cart = Cart(request)
    cart.remove(product)
    messages.info(request, f"Removed {product.name} from your cart.")
    return redirect("store:cart_detail")


def checkout(request):
    """Create an order from the current cart."""
    cart = Cart(request)
    summary = cart.get_summary()
    if not summary["items"]:
        messages.warning(request, "Your shopping cart is empty. Please add a product first.")
        return redirect("store:product_list")

    store_settings = StoreSettings.get_solo()

    if request.method == "POST":
        form = CheckoutForm(request.POST)
        if form.is_valid():
            fulfillment = form.cleaned_data["fulfillment_method"]
            summary = cart.get_summary(fulfillment_method=fulfillment)

            payment_plan = form.cleaned_data.get("payment_plan") or Order.PLAN_FULL
            if not summary["preorder_deposit_enabled"]:
                payment_plan = Order.PLAN_FULL

            amount_due_now = (
                summary["deposit_due_now"]
                if payment_plan == Order.PLAN_DEPOSIT
                else summary["total"]
            )

            with transaction.atomic():
                order = Order.objects.create(
                    full_name=form.cleaned_data["full_name"],
                    phone_number=form.cleaned_data["phone_number"],
                    email=form.cleaned_data.get("email", ""),
                    delivery_location=form.cleaned_data["delivery_location"],
                    order_notes=form.cleaned_data.get("order_notes", ""),
                    fulfillment_method=fulfillment,
                    subtotal=summary["subtotal"],
                    delivery_fee=summary["delivery_fee"],
                    delivery_fee_confirmed=summary["delivery_fee_confirmed"],
                    total_amount=summary["total"],
                    has_preorder_items=summary["has_preorder"],
                    payment_plan=payment_plan,
                    amount_due_now=amount_due_now,
                    status=Order.STATUS_AWAITING_PAYMENT,
                    payment_status=Order.PAY_UNPAID,
                )

                for item in summary["items"]:
                    prod = item["product"]
                    OrderItem.objects.create(
                        order=order,
                        product=prod,
                        product_name=prod.name,
                        unit_price=item["unit_price"],
                        quantity=item["quantity"],
                        line_total=item["line_total"],
                        availability_snapshot=prod.get_availability_display(),
                        estimated_delivery_snapshot=prod.estimated_delivery_period,
                        deposit_amount=item["line_deposit"],
                    )

                OrderStatusHistory.objects.create(
                    order=order,
                    status=Order.STATUS_ORDER_RECEIVED,
                    note="Order created by customer.",
                )
                OrderStatusHistory.objects.create(
                    order=order,
                    status=Order.STATUS_AWAITING_PAYMENT,
                    note="Awaiting customer payment selection.",
                )

            cart.clear()
            _authorize_order_in_session(request, order.order_number)
            messages.success(
                request,
                f"Order {order.order_number} created! Please select your payment method below.",
            )
            return redirect("store:order_payment", order_number=order.order_number)
    else:
        form = CheckoutForm()

    whatsapp_checkout_url = _build_whatsapp_order_inquiry_url(
        store_settings,
        "Hello NEWAME Bazaar, I need help placing my order on the website.",
    )

    return render(
        request,
        "store/checkout.html",
        {
            "form": form,
            "cart_summary": summary,
            "whatsapp_checkout_url": whatsapp_checkout_url,
        },
    )


@require_GET
def order_payment(request, order_number):
    """Display order summary, total, PayChangu options (if configured), and manual payment fallback."""
    order = get_object_or_404(Order.objects.prefetch_related("items", "payments"), order_number=order_number)
    if not _can_access_order(request, order):
        messages.warning(request, "Please verify your order number and phone number to view or pay for this order.")
        return redirect("store:order_track")

    if order.is_fully_paid or order.payment_status == Order.PAY_PAID:
        return redirect("store:order_confirmation", order_number=order.order_number)

    store_settings = StoreSettings.get_solo()
    paychangu_config = paychangu_service.get_config_status()
    manual_form = ManualPaymentForm()

    return render(
        request,
        "store/order_payment.html",
        {
            "order": order,
            "paychangu_config": paychangu_config,
            "manual_form": manual_form,
            "store_settings": store_settings,
        },
    )


@require_POST
def paychangu_initiate(request, order_number):
    """Initialize a PayChangu hosted checkout session and redirect the customer."""
    order = get_object_or_404(Order, order_number=order_number)
    if not _can_access_order(request, order):
        return HttpResponseForbidden("You are not authorized to pay for this order.")

    if not paychangu_service.is_paychangu_configured():
        messages.warning(request, "Online payment gateway is not yet configured.")
        return redirect("store:payment_setup_info")

    if order.outstanding_due_now <= Decimal("0.00"):
        messages.info(request, "There is no outstanding balance due on this order.")
        return redirect("store:order_confirmation", order_number=order.order_number)

    selected_method = request.POST.get("payment_method", PaymentTransaction.METHOD_CHECKOUT)
    enabled_codes = {m["code"] for m in paychangu_service.get_enabled_methods()}
    if selected_method not in enabled_codes:
        selected_method = PaymentTransaction.METHOD_CHECKOUT

    payment_tx = PaymentTransaction.objects.create(
        order=order,
        gateway=PaymentTransaction.GATEWAY_PAYCHANGU,
        payment_method=selected_method,
        amount=order.outstanding_due_now,
        currency="MWK",
        status=PaymentTransaction.STATUS_INITIATED,
        is_verified=False,
    )

    callback_url = settings.PAYMENT_CALLBACK_URL or request.build_absolute_uri(reverse("store:paychangu_webhook"))
    base_return_url = settings.PAYMENT_RETURN_URL or request.build_absolute_uri(reverse("store:paychangu_return"))
    separator = "&" if "?" in base_return_url else "?"
    return_url = f"{base_return_url}{separator}tx_ref={payment_tx.tx_ref}"

    try:
        checkout_url, raw_data = paychangu_service.initiate_standard_checkout(
            order=order,
            payment_tx=payment_tx,
            callback_url=callback_url,
            return_url=return_url,
        )
        payment_tx.raw_response = raw_data
        payment_tx.save(update_fields=["raw_response", "updated_at"])
        return redirect(checkout_url)
    except paychangu_service.PayChanguConfigError:
        payment_tx.status = PaymentTransaction.STATUS_FAILED
        payment_tx.save(update_fields=["status", "updated_at"])
        return redirect("store:payment_setup_info")
    except paychangu_service.PayChanguAPIError as exc:
        payment_tx.status = PaymentTransaction.STATUS_FAILED
        payment_tx.raw_response = {"error": str(exc)}
        payment_tx.save(update_fields=["status", "raw_response", "updated_at"])
        messages.error(request, f"Could not start PayChangu checkout: {exc}")
        return redirect("store:order_payment", order_number=order.order_number)


@require_GET
def paychangu_return(request):
    """
    Handle customer return from PayChangu checkout.
    NEVER trusts query params alone — always verifies server-side via PayChangu API.
    """
    tx_ref = request.GET.get("tx_ref", "").strip()
    if not tx_ref:
        messages.warning(request, "No transaction reference was provided.")
        return redirect("store:order_track")

    payment_tx = get_object_or_404(PaymentTransaction.objects.select_related("order"), tx_ref=tx_ref)
    order = payment_tx.order

    if not paychangu_service.is_paychangu_configured():
        return redirect("store:payment_setup_info")

    try:
        verify_data = paychangu_service.verify_transaction(tx_ref)
        ok, msg = paychangu_service.apply_verified_paychangu_result(payment_tx, verify_data)
        if ok:
            messages.success(request, "Your payment has been verified and confirmed!")
            if _can_access_order(request, order):
                return redirect("store:order_confirmation", order_number=order.order_number)
            messages.info(
                request,
                f"Payment verified for order {order.order_number}. Enter your phone number below to view your receipt.",
            )
            return redirect("store:order_track")
        else:
            messages.warning(request, msg)
            if _can_access_order(request, order):
                return redirect("store:order_payment", order_number=order.order_number)
            return redirect("store:order_track")
    except paychangu_service.PayChanguAPIError as exc:
        messages.warning(request, f"Could not immediately verify payment status: {exc}")
        if _can_access_order(request, order):
            return redirect("store:order_payment", order_number=order.order_number)
        return redirect("store:order_track")


@csrf_exempt
@require_POST
def paychangu_webhook(request):
    """
    Authenticated PayChangu webhook endpoint.
    1. Verifies HMAC-SHA256 `Signature` header against raw request body.
    2. Re-verifies transaction server-side via GET /verify-payment/{tx_ref}.
    3. Idempotently updates order status ONLY on verified success.
    """
    if not paychangu_service.is_paychangu_configured():
        return JsonResponse({"error": "Payment gateway not configured."}, status=503)

    signature = request.headers.get("Signature") or request.META.get("HTTP_SIGNATURE", "")
    if not paychangu_service.verify_webhook_signature(request.body, signature):
        logger.warning("Rejected PayChangu webhook due to invalid signature.")
        return JsonResponse({"error": "Invalid webhook signature."}, status=401)

    try:
        payload = json.loads(request.body.decode("utf-8"))
    except Exception:
        return JsonResponse({"error": "Invalid JSON payload."}, status=400)

    # PayChangu payloads may place tx_ref at top-level or under `data`
    tx_ref = str(
        payload.get("tx_ref")
        or (payload.get("data") or {}).get("tx_ref")
        or ""
    ).strip()

    if not tx_ref:
        return JsonResponse({"error": "Missing tx_ref."}, status=400)

    payment_tx = PaymentTransaction.objects.filter(tx_ref=tx_ref).select_related("order").first()
    if not payment_tx:
        logger.warning("PayChangu webhook received unknown tx_ref=%s", tx_ref)
        return JsonResponse({"status": "ignored", "reason": "unknown tx_ref"}, status=200)

    try:
        verify_data = paychangu_service.verify_transaction(tx_ref)
        ok, msg = paychangu_service.apply_verified_paychangu_result(payment_tx, verify_data)
        return JsonResponse({"status": "ok", "verified": ok, "message": msg}, status=200)
    except paychangu_service.PayChanguAPIError as exc:
        logger.error("Webhook server-side verify failed for tx_ref=%s: %s", tx_ref, exc)
        return JsonResponse({"error": "Verification failed."}, status=502)


@require_POST
def manual_payment_submit(request, order_number):
    """
    Submit manual payment reference & optional receipt.
    CRITICAL: Remains UNVERIFIED until administrator confirms funds arrived.
    """
    order = get_object_or_404(Order, order_number=order_number)
    if not _can_access_order(request, order):
        return HttpResponseForbidden("You are not authorized to submit payment for this order.")

    store_settings = StoreSettings.get_solo()
    if not store_settings.manual_payment_enabled:
        messages.error(request, "Manual payments are currently disabled.")
        return redirect("store:order_payment", order_number=order.order_number)

    form = ManualPaymentForm(request.POST, request.FILES)
    if form.is_valid():
        with transaction.atomic():
            PaymentTransaction.objects.create(
                order=order,
                gateway=PaymentTransaction.GATEWAY_MANUAL,
                payment_method=form.cleaned_data["payment_method"],
                amount=order.outstanding_due_now if order.outstanding_due_now > 0 else order.total_amount,
                currency="MWK",
                status=PaymentTransaction.STATUS_PENDING_VERIFICATION,
                is_verified=False,
                manual_reference=form.cleaned_data["manual_reference"].strip(),
                receipt_file=form.cleaned_data.get("receipt_file"),
            )
            order.payment_status = Order.PAY_PENDING_VERIFICATION
            order.save(update_fields=["payment_status", "updated_at"])
            order.record_status_change(
                Order.STATUS_PAYMENT_PENDING_VERIFICATION,
                note=(
                    f"Customer submitted manual payment reference ({form.cleaned_data['manual_reference'].strip()}). "
                    "Awaiting admin verification."
                ),
            )

        messages.info(
            request,
            "Your manual payment reference has been submitted and is PENDING VERIFICATION. "
            "Your order will be marked Paid only after we confirm the money has arrived.",
        )
        return redirect("store:order_confirmation", order_number=order.order_number)

    paychangu_config = paychangu_service.get_config_status()
    return render(
        request,
        "store/order_payment.html",
        {
            "order": order,
            "paychangu_config": paychangu_config,
            "manual_form": form,
            "store_settings": store_settings,
        },
    )


@require_GET
def order_confirmation(request, order_number):
    """Order confirmation page showing current verified payment & status."""
    order = get_object_or_404(
        Order.objects.prefetch_related("items", "payments", "history"),
        order_number=order_number,
    )
    if not _can_access_order(request, order):
        messages.warning(request, "Please enter your order number and phone number to view this order.")
        return redirect("store:order_track")

    return render(request, "store/order_confirmation.html", {"order": order})


@require_GET
def payment_setup_info(request):
    """Honest setup status page when PayChangu credentials are not yet configured."""
    config_status = paychangu_service.get_config_status()
    return render(request, "store/payment_setup.html", {"paychangu_config": config_status})


def order_track(request):
    """Public order tracking gated by BOTH order number and phone number."""
    order = None
    form = OrderTrackForm(request.POST or request.GET or None)

    if request.method == "POST" or (
        request.GET.get("order_number") and request.GET.get("phone_number")
    ):
        if form.is_valid():
            order_no = form.cleaned_data["order_number"].strip().upper()
            phone_digits = Order.normalize_phone(form.cleaned_data["phone_number"])

            candidate = (
                Order.objects.filter(order_number__iexact=order_no)
                .prefetch_related("items", "history", "payments")
                .first()
            )
            if candidate and Order.normalize_phone(candidate.phone_number)[-9:] == phone_digits[-9:]:
                order = candidate
                _authorize_order_in_session(request, order.order_number)
            else:
                messages.error(
                    request,
                    "No matching order found. Please check both your Order Number and Phone Number.",
                )

    return render(request, "store/order_track.html", {"form": form, "order": order})


@require_GET
def info_page(request, slug):
    """Customer trust & information pages (About, Contact, FAQ, Policies)."""
    page = get_object_or_404(InfoPage, slug=slug)
    return render(request, "store/info_page.html", {"page": page})


# --- PWA Endpoints ---

@require_GET
def pwa_manifest(request):
    manifest = {
        "name": "NEWAME Bazaar",
        "short_name": "NEWAME Bazaar",
        "description": "Global Shopping. Local Convenience. Online store in Blantyre, Malawi.",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#FAF9F6",
        "theme_color": "#0D5C46",
        "orientation": "portrait-primary",
        "icons": [
            {
                "src": "/static/icons/icon-192.png",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any maskable",
            },
            {
                "src": "/static/icons/icon-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any maskable",
            },
        ],
    }
    return JsonResponse(manifest, content_type="application/manifest+json")


@require_GET
def pwa_service_worker(request):
    sw_js = """
const CACHE_NAME = 'newame-bazaar-v1';
const OFFLINE_URL = '/offline/';
const PRECACHE_URLS = [
  OFFLINE_URL,
  '/static/css/style.css',
  '/static/js/app.js',
  '/static/icons/icon-192.png'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(PRECACHE_URLS))
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;
  const url = new URL(event.request.url);
  if (url.pathname.startsWith('/dashboard/') || url.pathname.startsWith('/payments/') || url.pathname.startsWith('/checkout/')) {
    return;
  }
  event.respondWith(
    fetch(event.request).catch(() =>
      caches.match(event.request).then((cached) => cached || caches.match(OFFLINE_URL))
    )
  );
});
"""
    return HttpResponse(sw_js.strip(), content_type="application/javascript")


@require_GET
def offline_page(request):
    return render(request, "store/offline.html")
