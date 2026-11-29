"""Database models for NEWAME Bazaar."""

import uuid
from decimal import Decimal, ROUND_HALF_UP
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from .validators import validate_image_upload, validate_receipt_upload


def quantize_mwk(amount):
    """Round a Decimal to 2 decimal places for MWK consistency."""
    if amount is None:
        return Decimal("0.00")
    return Decimal(amount).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class StoreSettings(models.Model):
    """Singleton-style store configuration managed by the administrator."""

    DELIVERY_FEE_TO_BE_CONFIRMED = "to_be_confirmed"
    DELIVERY_FEE_FIXED = "fixed"
    DELIVERY_FEE_MODES = [
        (DELIVERY_FEE_TO_BE_CONFIRMED, "To be confirmed with customer by admin"),
        (DELIVERY_FEE_FIXED, "Fixed delivery fee (MWK)"),
    ]

    DEPOSIT_PERCENTAGE = "percentage"
    DEPOSIT_FIXED = "fixed"
    DEPOSIT_TYPES = [
        (DEPOSIT_PERCENTAGE, "Percentage (%) of item price"),
        (DEPOSIT_FIXED, "Fixed amount (MWK)"),
    ]

    business_name = models.CharField(max_length=120, default="NEWAME Bazaar")
    tagline = models.CharField(max_length=200, default="Global Shopping. Local Convenience.")
    location = models.CharField(max_length=120, default="Blantyre, Malawi")

    # Contact & Social (left blank until owner configures their real details)
    whatsapp_number = models.CharField(
        max_length=30,
        blank=True,
        help_text="Enter full international digits without '+' (e.g., 265999000000). Leave blank to hide direct chat number.",
    )
    contact_email = models.EmailField(blank=True)
    facebook_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    tiktok_url = models.URLField(blank=True)

    # Delivery & Collection (never invented)
    delivery_fee_mode = models.CharField(
        max_length=30,
        choices=DELIVERY_FEE_MODES,
        default=DELIVERY_FEE_TO_BE_CONFIRMED,
    )
    default_delivery_fee = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Used only when Delivery Fee Mode is set to 'Fixed delivery fee (MWK)'.",
    )
    delivery_fee_note = models.TextField(
        default="Delivery charges depend on your location in Blantyre or elsewhere in Malawi and will be confirmed with you before dispatch.",
    )
    collection_instructions = models.TextField(
        default="Collection is available in Blantyre. We will confirm the exact pickup location and collection window once your order is ready.",
    )

    # Pre-order deposit defaults
    preorder_deposit_enabled = models.BooleanField(
        default=True,
        help_text="Allow customers to pay a deposit instead of full payment on pre-order items.",
    )
    preorder_deposit_type = models.CharField(
        max_length=20,
        choices=DEPOSIT_TYPES,
        default=DEPOSIT_PERCENTAGE,
    )
    preorder_deposit_value = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("50.00"),
        help_text="Percentage (e.g. 50 for 50%) or fixed MWK amount.",
    )

    # Manual payment fallback instructions (configurable by admin)
    manual_payment_enabled = models.BooleanField(default=True)
    airtel_money_instructions = models.TextField(
        blank=True,
        help_text="Your real Airtel Money merchant code / phone number and account name.",
    )
    tnm_mpamba_instructions = models.TextField(
        blank=True,
        help_text="Your real TNM Mpamba merchant code / phone number and account name.",
    )
    bank_transfer_instructions = models.TextField(
        blank=True,
        help_text="Your real bank name, account name, account number, and branch.",
    )
    manual_payment_note = models.TextField(
        default=(
            "After sending your manual payment, enter your transaction reference below and optionally upload a receipt. "
            "Your payment remains UNVERIFIED until our team confirms the money has actually arrived."
        ),
    )

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Store Settings"
        verbose_name_plural = "Store Settings"

    def __str__(self):
        return f"{self.business_name} Settings"

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def clean_whatsapp_digits(self):
        return "".join(ch for ch in (self.whatsapp_number or "") if ch.isdigit())


class Category(models.Model):
    """Product category."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True, blank=True)
    icon = models.CharField(
        max_length=60,
        default="bi-grid",
        help_text="Bootstrap Icons class name (e.g. bi-phone, bi-bag).",
    )
    description = models.TextField(blank=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "name"]
        verbose_name_plural = "Categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return f"{reverse('store:product_list')}?category={self.slug}"


class Product(models.Model):
    """Storefront product with optional pre-order deposit and private admin cost tracking."""

    AVAIL_IN_MALAWI = "in_malawi"
    AVAIL_PRE_ORDER = "pre_order"
    AVAIL_OUT_OF_STOCK = "out_of_stock"
    AVAILABILITY_CHOICES = [
        (AVAIL_IN_MALAWI, "Available in Malawi"),
        (AVAIL_PRE_ORDER, "Pre-order / importing"),
        (AVAIL_OUT_OF_STOCK, "Out of stock"),
    ]

    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
    )
    main_image = models.ImageField(
        upload_to="products/",
        blank=True,
        null=True,
        validators=[validate_image_upload],
    )
    description = models.TextField()
    selling_price = models.DecimalField(max_digits=12, decimal_places=2)
    original_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        blank=True,
        null=True,
        help_text="Optional higher original price to show a discount/special offer.",
    )
    availability = models.CharField(
        max_length=20,
        choices=AVAILABILITY_CHOICES,
        default=AVAIL_IN_MALAWI,
    )
    estimated_delivery_period = models.CharField(
        max_length=120,
        default="1–3 business days in Blantyre",
        help_text="e.g., '1–3 days in Blantyre' or '14–21 days (imported pre-order)'",
    )
    stock_quantity = models.PositiveIntegerField(
        default=1,
        help_text="Available units (for items in Malawi; ignored or optional for pre-orders).",
    )
    is_featured = models.BooleanField(default=False)
    is_new_arrival = models.BooleanField(default=False)
    is_trending = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    # Optional per-product pre-order deposit override
    allow_deposit_override = models.BooleanField(
        default=False,
        help_text="Enable custom deposit rules for this specific pre-order product instead of store default.",
    )
    deposit_type = models.CharField(
        max_length=20,
        choices=StoreSettings.DEPOSIT_TYPES,
        default=StoreSettings.DEPOSIT_PERCENTAGE,
    )
    deposit_value = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("50.00"),
    )

    # Admin-only cost & profit fields (NEVER exposed to customers)
    supplier_cost = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    shipping_cost = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    customs_other_cost = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_featured", "-created_at"]

    def clean(self):
        if self.selling_price is not None and self.selling_price <= 0:
            raise ValidationError({"selling_price": "Selling price must be greater than zero."})
        if self.original_price is not None and self.selling_price is not None:
            if self.original_price <= self.selling_price:
                raise ValidationError(
                    {"original_price": "Original price must be higher than selling price to show a discount."}
                )

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name)[:180] or "product"
            slug = base_slug
            counter = 1
            while Product.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter += 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("store:product_detail", kwargs={"slug": self.slug})

    @property
    def is_preorder(self):
        return self.availability == self.AVAIL_PRE_ORDER

    @property
    def is_purchasable(self):
        if not self.is_active or self.availability == self.AVAIL_OUT_OF_STOCK:
            return False
        if self.availability == self.AVAIL_IN_MALAWI and self.stock_quantity <= 0:
            return False
        return True

    @property
    def has_discount(self):
        return bool(self.original_price and self.original_price > self.selling_price)

    @property
    def savings_amount(self):
        if self.has_discount:
            return quantize_mwk(self.original_price - self.selling_price)
        return Decimal("0.00")

    @property
    def discount_percentage(self):
        if self.has_discount and self.original_price > 0:
            pct = ((self.original_price - self.selling_price) / self.original_price) * Decimal("100")
            return int(pct.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        return 0

    def get_unit_deposit_amount(self, store_settings=None):
        """Calculate the required deposit per unit if pre-order deposit applies."""
        if not self.is_preorder:
            return quantize_mwk(self.selling_price)

        if store_settings is None:
            store_settings = StoreSettings.get_solo()

        if self.allow_deposit_override:
            d_type = self.deposit_type
            d_val = self.deposit_value
        else:
            if not store_settings.preorder_deposit_enabled:
                return quantize_mwk(self.selling_price)
            d_type = store_settings.preorder_deposit_type
            d_val = store_settings.preorder_deposit_value

        if d_type == StoreSettings.DEPOSIT_FIXED:
            deposit = min(Decimal(d_val), Decimal(self.selling_price))
        else:
            pct = max(Decimal("0"), min(Decimal("100"), Decimal(d_val)))
            deposit = (Decimal(self.selling_price) * pct) / Decimal("100")

        return quantize_mwk(max(Decimal("0.00"), deposit))

    # --- Private Admin-Only Landed Cost & Profit Calculations ---
    @property
    def total_landed_cost(self):
        return quantize_mwk(
            (self.supplier_cost or Decimal("0.00"))
            + (self.shipping_cost or Decimal("0.00"))
            + (self.customs_other_cost or Decimal("0.00"))
        )

    @property
    def estimated_profit(self):
        return quantize_mwk((self.selling_price or Decimal("0.00")) - self.total_landed_cost)

    @property
    def estimated_profit_margin(self):
        if not self.selling_price or self.selling_price <= 0:
            return Decimal("0.00")
        margin = (self.estimated_profit / self.selling_price) * Decimal("100")
        return margin.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


class ProductImage(models.Model):
    """Additional gallery images for a product."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="products/gallery/", validators=[validate_image_upload])
    caption = models.CharField(max_length=140, blank=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "id"]

    def __str__(self):
        return f"Image for {self.product.name}"


class Advertisement(models.Model):
    """Promotional banners and adverts managed from the admin dashboard."""

    title = models.CharField(max_length=160)
    subtitle = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    image = models.ImageField(
        upload_to="adverts/",
        blank=True,
        null=True,
        validators=[validate_image_upload],
    )
    badge_text = models.CharField(
        max_length=40,
        blank=True,
        help_text="Optional badge label, e.g., 'Hot Deal', 'New Arrival', 'Limited Offer'.",
    )
    linked_product = models.ForeignKey(
        Product,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="adverts",
    )
    custom_url = models.CharField(
        max_length=255,
        blank=True,
        help_text="Optional relative path or URL if not linking to a specific product.",
    )
    cta_text = models.CharField(max_length=40, default="Shop Now")
    expiry_date = models.DateField(blank=True, null=True)
    is_featured_homepage = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["display_order", "-created_at"]

    def __str__(self):
        return self.title

    @property
    def is_expired(self):
        if not self.expiry_date:
            return False
        return self.expiry_date < timezone.localdate()

    @property
    def is_live(self):
        return self.is_active and not self.is_expired

    def get_target_url(self):
        if self.linked_product and self.linked_product.is_active:
            return self.linked_product.get_absolute_url()
        if self.custom_url:
            return self.custom_url
        return reverse("store:product_list")


class Order(models.Model):
    """Customer order with full lifecycle status tracking."""

    FULFILLMENT_DELIVERY = "delivery"
    FULFILLMENT_COLLECTION = "collection"
    FULFILLMENT_CHOICES = [
        (FULFILLMENT_DELIVERY, "Delivery"),
        (FULFILLMENT_COLLECTION, "Collection in Blantyre"),
    ]

    PLAN_FULL = "full"
    PLAN_DEPOSIT = "deposit"
    PAYMENT_PLAN_CHOICES = [
        (PLAN_FULL, "Full Payment"),
        (PLAN_DEPOSIT, "Pre-order Deposit"),
    ]

    STATUS_ORDER_RECEIVED = "order_received"
    STATUS_AWAITING_PAYMENT = "awaiting_payment"
    STATUS_PAYMENT_PENDING_VERIFICATION = "payment_pending_verification"
    STATUS_PAID = "paid"
    STATUS_CONFIRMED = "confirmed"
    STATUS_ORDERED_FROM_SUPPLIER = "ordered_from_supplier"
    STATUS_SHIPPED = "shipped"
    STATUS_ARRIVED_IN_MALAWI = "arrived_in_malawi"
    STATUS_READY_FOR_COLLECTION_DELIVERY = "ready_for_collection_delivery"
    STATUS_DELIVERED = "delivered"
    STATUS_CANCELLED = "cancelled"

    STATUS_CHOICES = [
        (STATUS_ORDER_RECEIVED, "Order received"),
        (STATUS_AWAITING_PAYMENT, "Awaiting payment"),
        (STATUS_PAYMENT_PENDING_VERIFICATION, "Payment pending verification"),
        (STATUS_PAID, "Paid"),
        (STATUS_CONFIRMED, "Confirmed"),
        (STATUS_ORDERED_FROM_SUPPLIER, "Ordered from supplier"),
        (STATUS_SHIPPED, "Shipped"),
        (STATUS_ARRIVED_IN_MALAWI, "Arrived in Malawi"),
        (STATUS_READY_FOR_COLLECTION_DELIVERY, "Ready for collection/delivery"),
        (STATUS_DELIVERED, "Delivered"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    PAY_UNPAID = "unpaid"
    PAY_PENDING_VERIFICATION = "pending_verification"
    PAY_PARTIAL = "partially_paid"
    PAY_PAID = "paid"
    PAY_FAILED = "failed"
    PAYMENT_STATUS_CHOICES = [
        (PAY_UNPAID, "Unpaid"),
        (PAY_PENDING_VERIFICATION, "Pending Verification"),
        (PAY_PARTIAL, "Deposit Paid (Balance Remaining)"),
        (PAY_PAID, "Paid in Full"),
        (PAY_FAILED, "Payment Failed"),
    ]

    order_number = models.CharField(max_length=32, unique=True, editable=False)
    full_name = models.CharField(max_length=150)
    phone_number = models.CharField(max_length=40)
    email = models.EmailField(blank=True)
    delivery_location = models.CharField(max_length=255)
    order_notes = models.TextField(blank=True)
    fulfillment_method = models.CharField(
        max_length=20,
        choices=FULFILLMENT_CHOICES,
        default=FULFILLMENT_DELIVERY,
    )

    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    delivery_fee = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    delivery_fee_confirmed = models.BooleanField(
        default=False,
        help_text="False when delivery charge is still to be confirmed with the customer.",
    )
    total_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))

    has_preorder_items = models.BooleanField(default=False)
    payment_plan = models.CharField(max_length=20, choices=PAYMENT_PLAN_CHOICES, default=PLAN_FULL)
    amount_due_now = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    amount_paid = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Only reflects verified payments.",
    )

    status = models.CharField(
        max_length=40,
        choices=STATUS_CHOICES,
        default=STATUS_ORDER_RECEIVED,
    )
    payment_status = models.CharField(
        max_length=30,
        choices=PAYMENT_STATUS_CHOICES,
        default=PAY_UNPAID,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.order_number:
            self.order_number = self.generate_order_number()
        self.total_amount = quantize_mwk(Decimal(self.subtotal) + Decimal(self.delivery_fee))
        super().save(*args, **kwargs)

    @staticmethod
    def generate_order_number():
        date_part = timezone.localdate().strftime("%Y%m%d")
        rand_part = uuid.uuid4().hex[:6].upper()
        return f"NWB-{date_part}-{rand_part}"

    def __str__(self):
        return f"{self.order_number} ({self.full_name})"

    @property
    def remaining_balance(self):
        return quantize_mwk(max(Decimal("0.00"), Decimal(self.total_amount) - Decimal(self.amount_paid)))

    @property
    def outstanding_due_now(self):
        return quantize_mwk(max(Decimal("0.00"), Decimal(self.amount_due_now) - Decimal(self.amount_paid)))

    @property
    def is_fully_paid(self):
        return self.amount_paid >= self.total_amount and self.total_amount > 0

    def record_status_change(self, new_status, note="", user=None):
        self.status = new_status
        self.save(update_fields=["status", "updated_at"])
        OrderStatusHistory.objects.create(
            order=self,
            status=new_status,
            note=note,
            updated_by=user,
        )

    @staticmethod
    def normalize_phone(phone):
        return "".join(ch for ch in (phone or "") if ch.isdigit())


class OrderItem(models.Model):
    """Snapshot of a product line inside an order."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True)
    product_name = models.CharField(max_length=200)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)
    availability_snapshot = models.CharField(max_length=30)
    estimated_delivery_snapshot = models.CharField(max_length=120)
    deposit_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))

    def __str__(self):
        return f"{self.quantity}x {self.product_name}"


class OrderStatusHistory(models.Model):
    """Audit trail of order status changes."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="history")
    status = models.CharField(max_length=40, choices=Order.STATUS_CHOICES)
    note = models.TextField(blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Order Status History"

    def __str__(self):
        return f"{self.order.order_number} -> {self.get_status_display()}"


class PaymentTransaction(models.Model):
    """Payment transaction record with strict verification state."""

    GATEWAY_PAYCHANGU = "paychangu"
    GATEWAY_MANUAL = "manual"
    GATEWAY_CHOICES = [
        (GATEWAY_PAYCHANGU, "PayChangu"),
        (GATEWAY_MANUAL, "Manual Payment"),
    ]

    METHOD_AIRTEL_MONEY = "airtel_money"
    METHOD_TNM_MPAMBA = "tnm_mpamba"
    METHOD_BANK_TRANSFER = "bank_transfer"
    METHOD_CARD = "card"
    METHOD_CHECKOUT = "paychangu_checkout"
    METHOD_CHOICES = [
        (METHOD_AIRTEL_MONEY, "Airtel Money"),
        (METHOD_TNM_MPAMBA, "TNM Mpamba"),
        (METHOD_BANK_TRANSFER, "Bank Transfer"),
        (METHOD_CARD, "Visa / Mastercard"),
        (METHOD_CHECKOUT, "PayChangu Online Checkout"),
    ]

    STATUS_INITIATED = "initiated"
    STATUS_PENDING_VERIFICATION = "pending_verification"
    STATUS_SUCCESSFUL = "successful"
    STATUS_FAILED = "failed"
    STATUS_CANCELLED = "cancelled"
    STATUS_CHOICES = [
        (STATUS_INITIATED, "Initiated"),
        (STATUS_PENDING_VERIFICATION, "Pending Verification"),
        (STATUS_SUCCESSFUL, "Successful (Verified)"),
        (STATUS_FAILED, "Failed"),
        (STATUS_CANCELLED, "Cancelled"),
    ]

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="payments")
    tx_ref = models.CharField(max_length=80, unique=True, editable=False)
    gateway = models.CharField(max_length=20, choices=GATEWAY_CHOICES)
    payment_method = models.CharField(max_length=30, choices=METHOD_CHOICES)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=10, default="MWK")
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default=STATUS_INITIATED)
    is_verified = models.BooleanField(default=False)

    gateway_reference = models.CharField(max_length=120, blank=True)
    manual_reference = models.CharField(max_length=120, blank=True)
    receipt_file = models.FileField(
        upload_to="receipts/",
        blank=True,
        null=True,
        validators=[validate_receipt_upload],
    )
    raw_response = models.JSONField(default=dict, blank=True)

    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="verified_payments",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.tx_ref:
            self.tx_ref = self.generate_tx_ref()
        super().save(*args, **kwargs)

    @staticmethod
    def generate_tx_ref():
        date_part = timezone.localdate().strftime("%Y%m%d")
        return f"NWB-TX-{date_part}-{uuid.uuid4().hex[:10].upper()}"

    def __str__(self):
        return f"{self.tx_ref} - {self.get_status_display()}"


class InfoPage(models.Model):
    """Editable customer trust, policy, and information pages."""

    slug = models.SlugField(max_length=80, unique=True)
    title = models.CharField(max_length=160)
    summary = models.CharField(max_length=255, blank=True)
    content = models.TextField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("store:info_page", kwargs={"slug": self.slug})
