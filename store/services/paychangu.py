"""
Official PayChangu Payment Gateway Integration for NEWAME Bazaar.

Docs reference: https://developer.paychangu.com/docs/welcome
- Initiate Standard Checkout: POST https://api.paychangu.com/payment
- Verify Payment: GET https://api.paychangu.com/verify-payment/{tx_ref}
- Webhook HMAC-SHA256 verification: Signature header vs HMAC-SHA256(raw_body, secret_key)
"""

import hashlib
import hmac
import logging
from decimal import Decimal
import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone

logger = logging.getLogger(__name__)


PAYMENT_METHOD_CATALOG = {
    "airtel_money": {
        "code": "airtel_money",
        "label": "Airtel Money",
        "description": "Pay securely using your Airtel Money wallet via PayChangu.",
        "icon": "bi-phone-fill",
    },
    "tnm_mpamba": {
        "code": "tnm_mpamba",
        "label": "TNM Mpamba",
        "description": "Pay securely using your TNM Mpamba wallet via PayChangu.",
        "icon": "bi-wallet2",
    },
    "bank_transfer": {
        "code": "bank_transfer",
        "label": "Bank Transfer",
        "description": "Pay via supported Malawi bank transfer through PayChangu.",
        "icon": "bi-bank",
    },
    "card": {
        "code": "card",
        "label": "Visa / Mastercard",
        "description": "Pay with debit or credit card via PayChangu secure checkout.",
        "icon": "bi-credit-card-2-front",
    },
}


class PayChanguConfigError(Exception):
    """Raised when PayChangu credentials are not configured."""


class PayChanguAPIError(Exception):
    """Raised when PayChangu API returns an error or network failure."""


def get_config_status():
    """Return non-secret diagnostic flags for admin and setup page."""
    secret_key = getattr(settings, "PAYCHANGU_SECRET_KEY", "")
    api_key = getattr(settings, "PAYCHANGU_API_KEY", "")
    mode = getattr(settings, "PAYCHANGU_MODE", "test")
    callback_url = getattr(settings, "PAYMENT_CALLBACK_URL", "")
    return_url = getattr(settings, "PAYMENT_RETURN_URL", "")

    return {
        "has_api_key": bool(api_key),
        "has_secret_key": bool(secret_key),
        "is_configured": bool(secret_key),
        "mode": mode if mode in ("test", "live") else "test",
        "has_callback_url": bool(callback_url),
        "has_return_url": bool(return_url),
        "enabled_methods": get_enabled_methods(),
    }


def is_paychangu_configured():
    """PayChangu requires a valid secret key in environment variables."""
    return bool(getattr(settings, "PAYCHANGU_SECRET_KEY", "").strip())


def get_enabled_methods():
    """Return only enabled payment method metadata when PayChangu is configured."""
    if not is_paychangu_configured():
        return []
    configured_codes = getattr(settings, "PAYCHANGU_ENABLED_METHODS", [])
    return [
        PAYMENT_METHOD_CATALOG[code]
        for code in configured_codes
        if code in PAYMENT_METHOD_CATALOG
    ]


def _get_headers():
    secret_key = getattr(settings, "PAYCHANGU_SECRET_KEY", "").strip()
    if not secret_key:
        raise PayChanguConfigError("PAYCHANGU_SECRET_KEY is not configured.")
    return {
        "Authorization": f"Bearer {secret_key}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }


def split_customer_name(full_name):
    parts = (full_name or "").strip().split(None, 1)
    first = parts[0] if parts else "Customer"
    last = parts[1] if len(parts) > 1 else "NEWAME"
    return first[:50], last[:50]


def initiate_standard_checkout(order, payment_tx, callback_url, return_url):
    """
    Create a hosted checkout session with PayChangu (`POST /payment`).
    Returns the `checkout_url` and raw JSON response.
    """
    if not is_paychangu_configured():
        raise PayChanguConfigError("PayChangu gateway is not configured yet.")

    base_url = getattr(settings, "PAYCHANGU_BASE_URL", "https://api.paychangu.com").rstrip("/")
    endpoint = f"{base_url}/payment"

    first_name, last_name = split_customer_name(order.full_name)
    # PayChangu expects integer/numeric string amount in MWK
    amount_int = int(Decimal(payment_tx.amount).to_integral_value())

    payload = {
        "amount": str(amount_int),
        "currency": "MWK",
        "tx_ref": payment_tx.tx_ref,
        "callback_url": callback_url,
        "return_url": return_url,
        "first_name": first_name,
        "last_name": last_name,
        "customization": {
            "title": "NEWAME Bazaar",
            "description": f"Order {order.order_number}",
        },
        "meta": {
            "order_number": order.order_number,
            "payment_method_choice": payment_tx.payment_method,
            "mode": getattr(settings, "PAYCHANGU_MODE", "test"),
        },
    }
    if order.email:
        payload["email"] = order.email

    try:
        response = requests.post(
            endpoint,
            json=payload,
            headers=_get_headers(),
            timeout=20,
        )
        data = response.json()
    except requests.RequestException as exc:
        logger.exception("PayChangu initiation network error for tx_ref=%s", payment_tx.tx_ref)
        raise PayChanguAPIError("Could not reach PayChangu servers. Please try again.") from exc
    except ValueError as exc:
        raise PayChanguAPIError("Invalid response received from PayChangu.") from exc

    if response.status_code not in (200, 201) or data.get("status") != "success":
        msg = data.get("message") or "Unable to initialize PayChangu checkout."
        raise PayChanguAPIError(msg)

    checkout_url = (data.get("data") or {}).get("checkout_url")
    if not checkout_url:
        raise PayChanguAPIError("PayChangu did not return a checkout URL.")

    return checkout_url, data


def verify_transaction(tx_ref):
    """
    Verify transaction status server-side via `GET /verify-payment/{tx_ref}`.
    Returns parsed JSON dictionary from PayChangu.
    """
    if not is_paychangu_configured():
        raise PayChanguConfigError("PayChangu gateway is not configured yet.")

    base_url = getattr(settings, "PAYCHANGU_BASE_URL", "https://api.paychangu.com").rstrip("/")
    endpoint = f"{base_url}/verify-payment/{tx_ref}"

    try:
        response = requests.get(endpoint, headers=_get_headers(), timeout=20)
        data = response.json()
    except requests.RequestException as exc:
        logger.exception("PayChangu verify network error for tx_ref=%s", tx_ref)
        raise PayChanguAPIError("Network error while verifying payment with PayChangu.") from exc
    except ValueError as exc:
        raise PayChanguAPIError("Invalid JSON response from PayChangu verification endpoint.") from exc

    if response.status_code != 200:
        msg = data.get("message") or "PayChangu verification returned an error."
        raise PayChanguAPIError(msg)

    return data


def verify_webhook_signature(raw_body: bytes, signature_header: str) -> bool:
    """
    Verify PayChangu webhook HMAC-SHA256 signature against raw payload bytes.
    """
    if not signature_header:
        return False
    secret = (
        getattr(settings, "PAYCHANGU_WEBHOOK_SECRET", "").strip()
        or getattr(settings, "PAYCHANGU_SECRET_KEY", "").strip()
    )
    if not secret:
        return False

    expected = hmac.new(
        secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected.lower(), signature_header.strip().lower())


def apply_verified_paychangu_result(payment_tx, verify_data):
    """
    Idempotently inspect PayChangu verification response and update PaymentTransaction & Order
    ONLY when tx_ref, currency, amount, and status are verified successful.
    """
    from store.models import Order, PaymentTransaction

    tx_data = verify_data.get("data") or {}
    api_status = str(verify_data.get("status", "")).lower()
    tx_status = str(tx_data.get("status", "")).lower()
    returned_ref = str(tx_data.get("tx_ref", ""))
    returned_currency = str(tx_data.get("currency", "")).upper()

    try:
        returned_amount = Decimal(str(tx_data.get("amount", "0")))
    except Exception:
        returned_amount = Decimal("0.00")

    with transaction.atomic():
        # Lock transaction row to prevent duplicate concurrent processing
        locked_tx = (
            PaymentTransaction.objects.select_for_update()
            .select_related("order")
            .get(pk=payment_tx.pk)
        )
        locked_order = Order.objects.select_for_update().get(pk=locked_tx.order_id)

        # Already verified previously -> idempotent no-op
        if locked_tx.is_verified and locked_tx.status == PaymentTransaction.STATUS_SUCCESSFUL:
            return True, "Payment already verified."

        locked_tx.raw_response = verify_data
        gateway_ref = str(tx_data.get("reference") or tx_data.get("charge_id") or "")
        if gateway_ref:
            locked_tx.gateway_reference = gateway_ref

        is_valid_success = (
            api_status == "success"
            and tx_status in ("success", "successful")
            and returned_ref == locked_tx.tx_ref
            and returned_currency == locked_tx.currency.upper()
            and returned_amount >= locked_tx.amount
        )

        if is_valid_success:
            locked_tx.status = PaymentTransaction.STATUS_SUCCESSFUL
            locked_tx.is_verified = True
            locked_tx.verified_at = timezone.now()
            locked_tx.save()

            locked_order.amount_paid = (locked_order.amount_paid or Decimal("0.00")) + locked_tx.amount
            if locked_order.amount_paid >= locked_order.total_amount:
                locked_order.payment_status = Order.PAY_PAID
            else:
                locked_order.payment_status = Order.PAY_PARTIAL
            locked_order.save(update_fields=["amount_paid", "payment_status", "updated_at"])

            if locked_order.status in (
                Order.STATUS_ORDER_RECEIVED,
                Order.STATUS_AWAITING_PAYMENT,
                Order.STATUS_PAYMENT_PENDING_VERIFICATION,
            ):
                locked_order.record_status_change(
                    Order.STATUS_PAID,
                    note=f"Verified PayChangu payment ({locked_tx.tx_ref}).",
                )
            return True, "Payment verified successfully."

        if tx_status in ("failed", "cancelled", "expired"):
            locked_tx.status = PaymentTransaction.STATUS_FAILED
            locked_tx.is_verified = False
            locked_tx.save()
            if locked_order.payment_status == Order.PAY_UNPAID:
                locked_order.payment_status = Order.PAY_FAILED
                locked_order.save(update_fields=["payment_status", "updated_at"])
            return False, "Payment was not completed or failed."

        # Still pending
        locked_tx.save()
        return False, "Payment is still pending confirmation."
