"""Comprehensive tests for NEWAME Bazaar core commerce, security, and PayChangu flows."""

import hashlib
import hmac
import json
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from store.models import (
    Advertisement,
    Category,
    InfoPage,
    Order,
    PaymentTransaction,
    Product,
    StoreSettings,
)


User = get_user_model()


class NewameBazaarTests(TestCase):
    def setUp(self):
        self.settings_obj = StoreSettings.get_solo()
        self.cat_electronics = Category.objects.create(
            name="Electronics", slug="electronics", icon="bi-cpu", display_order=1
        )
        self.cat_solar = Category.objects.create(
            name="Solar and Rechargeable Products",
            slug="solar-and-rechargeable-products",
            icon="bi-sun",
            display_order=2,
        )
        self.staff_user = User.objects.create_user(
            username="owner",
            password="StrongTestPassword123!",
            is_staff=True,
            is_superuser=True,
        )
        self.customer_user = User.objects.create_user(
            username="buyer",
            password="BuyerPassword123!",
            is_staff=False,
        )

    def test_product_creation_and_profit_calculations(self):
        product = Product.objects.create(
            name="Solar Lantern Pro",
            category=self.cat_solar,
            description="Bright rechargeable solar lantern.",
            selling_price=Decimal("45000.00"),
            original_price=Decimal("50000.00"),
            availability=Product.AVAIL_IN_MALAWI,
            stock_quantity=10,
            is_featured=True,
            supplier_cost=Decimal("22000.00"),
            shipping_cost=Decimal("5000.00"),
            customs_other_cost=Decimal("3000.00"),
        )
        self.assertEqual(product.total_landed_cost, Decimal("30000.00"))
        self.assertEqual(product.estimated_profit, Decimal("15000.00"))
        self.assertEqual(product.estimated_profit_margin, Decimal("33.3"))
        self.assertTrue(product.has_discount)
        self.assertEqual(product.discount_percentage, 10)

        # Ensure customers NEVER see private supplier cost or profit on product page
        resp = self.client.get(product.get_absolute_url())
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "22,000")
        self.assertNotContains(resp, "Landed Cost")

    def test_cart_checkout_and_order_tracking_access_control(self):
        product = Product.objects.create(
            name="Wireless Earbuds",
            category=self.cat_electronics,
            description="Bluetooth earbuds.",
            selling_price=Decimal("35000.00"),
            availability=Product.AVAIL_IN_MALAWI,
            stock_quantity=5,
        )

        # Add 2 units to cart
        resp = self.client.post(
            reverse("store:cart_add", args=[product.id]),
            {"quantity": 2},
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "MWK 70,000")

        # Checkout
        resp = self.client.post(
            reverse("store:checkout"),
            {
                "full_name": "Chisomo Banda",
                "phone_number": "0999123456",
                "email": "chisomo@example.com",
                "fulfillment_method": Order.FULFILLMENT_DELIVERY,
                "delivery_location": "Sunnyside, Blantyre",
                "order_notes": "Call on arrival",
            },
            follow=True,
        )
        self.assertEqual(resp.status_code, 200)
        order = Order.objects.get()
        self.assertEqual(order.subtotal, Decimal("70000.00"))
        self.assertEqual(order.total_amount, Decimal("70000.00"))
        self.assertFalse(order.delivery_fee_confirmed)
        self.assertEqual(order.status, Order.STATUS_AWAITING_PAYMENT)

        # Different anonymous client CANNOT view order payment or confirmation without verifying phone
        other_client = self.client_class()
        unauth_resp = other_client.get(
            reverse("store:order_confirmation", args=[order.order_number])
        )
        self.assertEqual(unauth_resp.status_code, 302)

        # Wrong phone number on Track Order fails
        bad_track = other_client.post(
            reverse("store:order_track"),
            {"order_number": order.order_number, "phone_number": "0888000000"},
        )
        self.assertNotContains(bad_track, "Sunnyside, Blantyre")

        # Correct Order Number + Phone Number grants tracking view
        good_track = other_client.post(
            reverse("store:order_track"),
            {"order_number": order.order_number, "phone_number": "+265999123456"},
        )
        self.assertContains(good_track, order.order_number)
        self.assertContains(good_track, "Wireless Earbuds")

    def test_preorder_deposit_and_manual_payment_verification(self):
        preorder_prod = Product.objects.create(
            name="Imported Inverter",
            category=self.cat_solar,
            description="3kVA solar inverter.",
            selling_price=Decimal("200000.00"),
            availability=Product.AVAIL_PRE_ORDER,
            estimated_delivery_period="14–21 days",
        )
        self.client.post(reverse("store:cart_add", args=[preorder_prod.id]), {"quantity": 1})
        self.client.post(
            reverse("store:checkout"),
            {
                "full_name": "Thoko Phiri",
                "phone_number": "0888112233",
                "fulfillment_method": Order.FULFILLMENT_COLLECTION,
                "delivery_location": "Blantyre CBD",
                "payment_plan": Order.PLAN_DEPOSIT,
            },
        )
        order = Order.objects.get()
        self.assertTrue(order.has_preorder_items)
        self.assertEqual(order.payment_plan, Order.PLAN_DEPOSIT)
        # Default 50% deposit
        self.assertEqual(order.amount_due_now, Decimal("100000.00"))

        # Submit manual payment
        self.client.post(
            reverse("store:manual_payment_submit", args=[order.order_number]),
            {
                "payment_method": PaymentTransaction.METHOD_AIRTEL_MONEY,
                "manual_reference": "AM-REF-998877",
            },
        )
        order.refresh_from_db()
        tx = PaymentTransaction.objects.get(order=order)
        self.assertFalse(tx.is_verified)
        self.assertEqual(tx.status, PaymentTransaction.STATUS_PENDING_VERIFICATION)
        self.assertEqual(order.amount_paid, Decimal("0.00"))
        self.assertEqual(order.payment_status, Order.PAY_PENDING_VERIFICATION)

        # Dashboard verified sales MUST be 0 before admin confirms
        self.client.force_login(self.staff_user)
        dash = self.client.get(reverse("dashboard:index"))
        self.assertEqual(dash.context["total_verified_sales"], Decimal("0.00"))

        # Admin explicitly confirms manual payment
        self.client.post(reverse("dashboard:confirm_manual_payment", args=[tx.id]))
        tx.refresh_from_db()
        order.refresh_from_db()
        self.assertTrue(tx.is_verified)
        self.assertEqual(order.amount_paid, Decimal("100000.00"))
        self.assertEqual(order.payment_status, Order.PAY_PARTIAL)

        dash_after = self.client.get(reverse("dashboard:index"))
        self.assertEqual(dash_after.context["total_verified_sales"], Decimal("100000.00"))

    def test_unconfigured_paychangu_redirects_to_setup_page(self):
        product = Product.objects.create(
            name="Phone Case",
            category=self.cat_electronics,
            description="Protective case.",
            selling_price=Decimal("10000.00"),
            availability=Product.AVAIL_IN_MALAWI,
            stock_quantity=3,
        )
        self.client.post(reverse("store:cart_add", args=[product.id]), {"quantity": 1})
        self.client.post(
            reverse("store:checkout"),
            {
                "full_name": "Kondwani",
                "phone_number": "0991234567",
                "fulfillment_method": Order.FULFILLMENT_DELIVERY,
                "delivery_location": "Limbe",
            },
        )
        order = Order.objects.get()
        with override_settings(PAYCHANGU_SECRET_KEY="", PAYCHANGU_API_KEY=""):
            resp = self.client.post(
                reverse("store:paychangu_initiate", args=[order.order_number])
            )
            self.assertRedirects(resp, reverse("store:payment_setup_info"))

    @override_settings(
        PAYCHANGU_API_KEY="pub-test-123",
        PAYCHANGU_SECRET_KEY="sec-test-secret",
        PAYCHANGU_MODE="test",
    )
    @patch("store.services.paychangu.requests.get")
    @patch("store.services.paychangu.requests.post")
    def test_paychangu_sandbox_initiate_return_and_webhook_security(self, mock_post, mock_get):
        product = Product.objects.create(
            name="Power Bank 20000mAh",
            category=self.cat_electronics,
            description="Fast charging power bank.",
            selling_price=Decimal("55000.00"),
            availability=Product.AVAIL_IN_MALAWI,
            stock_quantity=4,
        )
        self.client.post(reverse("store:cart_add", args=[product.id]), {"quantity": 1})
        self.client.post(
            reverse("store:checkout"),
            {
                "full_name": "Mphatso Mwale",
                "phone_number": "0998765432",
                "email": "mphatso@example.com",
                "fulfillment_method": Order.FULFILLMENT_DELIVERY,
                "delivery_location": "Chilomoni, Blantyre",
            },
        )
        order = Order.objects.get()

        # Mock POST /payment
        post_resp = MagicMock()
        post_resp.status_code = 200
        post_resp.json.return_value = {
            "status": "success",
            "data": {"checkout_url": "https://checkout.paychangu.com/test-session-123"},
        }
        mock_post.return_value = post_resp

        init_resp = self.client.post(
            reverse("store:paychangu_initiate", args=[order.order_number]),
            {"payment_method": "airtel_money"},
        )
        self.assertEqual(init_resp.status_code, 302)
        self.assertEqual(init_resp.url, "https://checkout.paychangu.com/test-session-123")

        tx = PaymentTransaction.objects.get(order=order)
        self.assertFalse(tx.is_verified)

        # Mock GET /verify-payment/{tx_ref}
        get_resp = MagicMock()
        get_resp.status_code = 200
        get_resp.json.return_value = {
            "status": "success",
            "data": {
                "tx_ref": tx.tx_ref,
                "status": "success",
                "currency": "MWK",
                "amount": 55000,
                "reference": "PC-999111",
            },
        }
        mock_get.return_value = get_resp

        # Invalid webhook signature MUST be rejected with 401
        raw_body = json.dumps({"tx_ref": tx.tx_ref, "status": "success"}).encode("utf-8")
        bad_wh = self.client.post(
            reverse("store:paychangu_webhook"),
            data=raw_body,
            content_type="application/json",
            HTTP_SIGNATURE="invalid-sig",
        )
        self.assertEqual(bad_wh.status_code, 401)
        order.refresh_from_db()
        self.assertEqual(order.amount_paid, Decimal("0.00"))

        # Valid HMAC-SHA256 webhook verifies and marks order paid
        valid_sig = hmac.new(
            b"sec-test-secret", raw_body, hashlib.sha256
        ).hexdigest()
        good_wh = self.client.post(
            reverse("store:paychangu_webhook"),
            data=raw_body,
            content_type="application/json",
            HTTP_SIGNATURE=valid_sig,
        )
        self.assertEqual(good_wh.status_code, 200)
        order.refresh_from_db()
        tx.refresh_from_db()
        self.assertTrue(tx.is_verified)
        self.assertEqual(order.amount_paid, Decimal("55000.00"))
        self.assertEqual(order.payment_status, Order.PAY_PAID)
        self.assertEqual(order.status, Order.STATUS_PAID)

        # Duplicate webhook / return call must remain idempotent (no double counting!)
        dup_wh = self.client.post(
            reverse("store:paychangu_webhook"),
            data=raw_body,
            content_type="application/json",
            HTTP_SIGNATURE=valid_sig,
        )
        self.assertEqual(dup_wh.status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.amount_paid, Decimal("55000.00"))

    def test_dashboard_requires_staff_and_pwa_endpoints_work(self):
        # Anonymous user redirected to login
        anon = self.client.get(reverse("dashboard:index"))
        self.assertEqual(anon.status_code, 302)

        # Non-staff user redirected to login
        self.client.force_login(self.customer_user)
        non_staff = self.client.get(reverse("dashboard:index"))
        self.assertEqual(non_staff.status_code, 302)

        # PWA endpoints
        manifest_resp = self.client.get(reverse("store:pwa_manifest"))
        self.assertEqual(manifest_resp.status_code, 200)
        self.assertEqual(manifest_resp.json()["name"], "NEWAME Bazaar")

        sw_resp = self.client.get(reverse("store:pwa_sw"))
        self.assertEqual(sw_resp.status_code, 200)
