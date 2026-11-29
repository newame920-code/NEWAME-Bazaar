"""Forms for storefront checkout, manual payment, order tracking, and admin dashboard."""

from django import forms
from django.forms import inlineformset_factory
from .models import (
    Advertisement,
    InfoPage,
    Order,
    PaymentTransaction,
    Product,
    ProductImage,
    StoreSettings,
)


class CheckoutForm(forms.Form):
    full_name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Chisomo Banda"}),
    )
    phone_number = forms.CharField(
        max_length=40,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., 0999 123 456 or +265..."}),
    )
    email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "Optional — for email updates"}),
    )
    fulfillment_method = forms.ChoiceField(
        choices=Order.FULFILLMENT_CHOICES,
        initial=Order.FULFILLMENT_DELIVERY,
        widget=forms.RadioSelect(attrs={"class": "form-check-input"}),
    )
    delivery_location = forms.CharField(
        max_length=255,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Area / Street / Landmark (e.g., Ndirande, Sunnyside, Limbe, Lilongwe Area 18)",
            }
        ),
    )
    payment_plan = forms.ChoiceField(
        choices=Order.PAYMENT_PLAN_CHOICES,
        initial=Order.PLAN_FULL,
        required=False,
        widget=forms.RadioSelect(attrs={"class": "form-check-input"}),
    )
    order_notes = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Size, colour, preferred delivery time, or any special instructions...",
            }
        ),
    )

    def clean_phone_number(self):
        raw = self.cleaned_data["phone_number"].strip()
        digits = Order.normalize_phone(raw)
        if len(digits) < 9:
            raise forms.ValidationError("Please enter a valid Malawi or international phone number.")
        return raw


class ManualPaymentForm(forms.Form):
    MANUAL_METHOD_CHOICES = [
        (PaymentTransaction.METHOD_AIRTEL_MONEY, "Airtel Money"),
        (PaymentTransaction.METHOD_TNM_MPAMBA, "TNM Mpamba"),
        (PaymentTransaction.METHOD_BANK_TRANSFER, "Bank Transfer"),
    ]

    payment_method = forms.ChoiceField(
        choices=MANUAL_METHOD_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    manual_reference = forms.CharField(
        max_length=120,
        label="Transaction ID / Payment Reference",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Enter the SMS transaction ID or bank reference",
            }
        ),
    )
    receipt_file = forms.FileField(
        required=False,
        label="Supporting Receipt (Optional — JPG, PNG, WEBP, or PDF, max 5 MB)",
        widget=forms.ClearableFileInput(attrs={"class": "form-control", "accept": ".jpg,.jpeg,.png,.webp,.pdf"}),
    )

    def clean_receipt_file(self):
        f = self.cleaned_data.get("receipt_file")
        if f:
            from .validators import validate_receipt_upload
            validate_receipt_upload(f)
        return f


class OrderTrackForm(forms.Form):
    order_number = forms.CharField(
        max_length=32,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., NWB-20261125-AB12CD"}),
    )
    phone_number = forms.CharField(
        max_length=40,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Phone number used when ordering"}),
    )


# --- Dashboard Admin Forms ---

class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "name",
            "category",
            "main_image",
            "description",
            "selling_price",
            "original_price",
            "availability",
            "estimated_delivery_period",
            "stock_quantity",
            "is_featured",
            "is_new_arrival",
            "is_trending",
            "is_active",
            "allow_deposit_override",
            "deposit_type",
            "deposit_value",
            "supplier_cost",
            "shipping_cost",
            "customs_other_cost",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "main_image": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
            "selling_price": forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
            "original_price": forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
            "availability": forms.Select(attrs={"class": "form-select"}),
            "estimated_delivery_period": forms.TextInput(attrs={"class": "form-control"}),
            "stock_quantity": forms.NumberInput(attrs={"class": "form-control", "min": "0"}),
            "is_featured": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "is_new_arrival": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "is_trending": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "allow_deposit_override": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "deposit_type": forms.Select(attrs={"class": "form-select"}),
            "deposit_value": forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
            "supplier_cost": forms.NumberInput(attrs={"class": "form-control cost-input", "step": "0.01"}),
            "shipping_cost": forms.NumberInput(attrs={"class": "form-control cost-input", "step": "0.01"}),
            "customs_other_cost": forms.NumberInput(attrs={"class": "form-control cost-input", "step": "0.01"}),
        }


ProductImageFormSet = inlineformset_factory(
    Product,
    ProductImage,
    fields=["image", "caption", "display_order"],
    extra=3,
    can_delete=True,
    widgets={
        "image": forms.ClearableFileInput(attrs={"class": "form-control form-control-sm"}),
        "caption": forms.TextInput(attrs={"class": "form-control form-control-sm", "placeholder": "Optional caption"}),
        "display_order": forms.NumberInput(attrs={"class": "form-control form-control-sm", "min": "0"}),
    },
)


class AdvertisementForm(forms.ModelForm):
    class Meta:
        model = Advertisement
        fields = [
            "title",
            "subtitle",
            "description",
            "image",
            "badge_text",
            "linked_product",
            "custom_url",
            "cta_text",
            "expiry_date",
            "is_featured_homepage",
            "is_active",
            "display_order",
        ]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "subtitle": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "image": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "badge_text": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Special Offer"}),
            "linked_product": forms.Select(attrs={"class": "form-select"}),
            "custom_url": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., /products/?offers=1"}),
            "cta_text": forms.TextInput(attrs={"class": "form-control"}),
            "expiry_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "is_featured_homepage": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "display_order": forms.NumberInput(attrs={"class": "form-control", "min": "0"}),
        }


class OrderStatusUpdateForm(forms.Form):
    status = forms.ChoiceField(
        choices=Order.STATUS_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    note = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={"class": "form-control", "rows": 2, "placeholder": "Optional status note for audit log & customer"}
        ),
    )


class OrderDeliveryFeeForm(forms.Form):
    delivery_fee = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=0,
        widget=forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
    )
    delivery_fee_confirmed = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )


class StoreSettingsForm(forms.ModelForm):
    class Meta:
        model = StoreSettings
        fields = [
            "business_name",
            "tagline",
            "location",
            "whatsapp_number",
            "contact_email",
            "facebook_url",
            "instagram_url",
            "tiktok_url",
            "delivery_fee_mode",
            "default_delivery_fee",
            "delivery_fee_note",
            "collection_instructions",
            "preorder_deposit_enabled",
            "preorder_deposit_type",
            "preorder_deposit_value",
            "manual_payment_enabled",
            "airtel_money_instructions",
            "tnm_mpamba_instructions",
            "bank_transfer_instructions",
            "manual_payment_note",
        ]
        widgets = {
            "business_name": forms.TextInput(attrs={"class": "form-control"}),
            "tagline": forms.TextInput(attrs={"class": "form-control"}),
            "location": forms.TextInput(attrs={"class": "form-control"}),
            "whatsapp_number": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., 265999000000"}),
            "contact_email": forms.EmailInput(attrs={"class": "form-control"}),
            "facebook_url": forms.URLInput(attrs={"class": "form-control"}),
            "instagram_url": forms.URLInput(attrs={"class": "form-control"}),
            "tiktok_url": forms.URLInput(attrs={"class": "form-control"}),
            "delivery_fee_mode": forms.Select(attrs={"class": "form-select"}),
            "default_delivery_fee": forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
            "delivery_fee_note": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "collection_instructions": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "preorder_deposit_enabled": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "preorder_deposit_type": forms.Select(attrs={"class": "form-select"}),
            "preorder_deposit_value": forms.NumberInput(attrs={"class": "form-control", "step": "0.01"}),
            "manual_payment_enabled": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "airtel_money_instructions": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "tnm_mpamba_instructions": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "bank_transfer_instructions": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "manual_payment_note": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }


class InfoPageForm(forms.ModelForm):
    class Meta:
        model = InfoPage
        fields = ["title", "summary", "content"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "summary": forms.TextInput(attrs={"class": "form-control"}),
            "content": forms.Textarea(attrs={"class": "form-control", "rows": 12}),
        }
