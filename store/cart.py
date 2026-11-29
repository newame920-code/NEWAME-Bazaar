"""Session-based shopping cart backed by database product records."""

from decimal import Decimal
from .models import Product, StoreSettings, quantize_mwk


CART_SESSION_ID = "newame_cart"


class Cart:
    """Clean, validated shopping cart stored in Django session."""

    def __init__(self, request):
        self.session = request.session
        cart = self.session.get(CART_SESSION_ID)
        if cart is None:
            cart = self.session[CART_SESSION_ID] = {}
        self.cart = cart

    def add(self, product, quantity=1, override_quantity=False):
        product_id = str(product.id)
        if product_id not in self.cart:
            self.cart[product_id] = {"quantity": 0}
        if override_quantity:
            self.cart[product_id]["quantity"] = quantity
        else:
            self.cart[product_id]["quantity"] += quantity

        # Enforce stock cap for items in Malawi
        if product.availability == Product.AVAIL_IN_MALAWI and product.stock_quantity > 0:
            self.cart[product_id]["quantity"] = min(
                self.cart[product_id]["quantity"],
                product.stock_quantity,
            )

        if self.cart[product_id]["quantity"] <= 0:
            self.remove(product)
        else:
            self.save()

    def remove(self, product):
        product_id = str(product.id)
        if product_id in self.cart:
            del self.cart[product_id]
            self.save()

    def clear(self):
        self.session.pop(CART_SESSION_ID, None)
        self.save()

    def save(self):
        self.session.modified = True

    def __iter__(self):
        product_ids = list(self.cart.keys())
        products = Product.objects.filter(id__in=product_ids, is_active=True).select_related("category")
        product_map = {str(p.id): p for p in products}
        store_settings = StoreSettings.get_solo()

        for pid in product_ids:
            product = product_map.get(pid)
            if not product or not product.is_purchasable:
                continue
            qty = int(self.cart[pid].get("quantity", 1))
            if product.availability == Product.AVAIL_IN_MALAWI and product.stock_quantity > 0:
                qty = min(qty, product.stock_quantity)
            if qty <= 0:
                continue
            line_total = quantize_mwk(product.selling_price * qty)
            unit_deposit = product.get_unit_deposit_amount(store_settings=store_settings)
            line_deposit = quantize_mwk(unit_deposit * qty)
            yield {
                "product": product,
                "quantity": qty,
                "unit_price": product.selling_price,
                "line_total": line_total,
                "unit_deposit": unit_deposit,
                "line_deposit": line_deposit,
                "is_preorder": product.is_preorder,
            }

    def __len__(self):
        return sum(item["quantity"] for item in self)

    def get_summary(self, fulfillment_method="delivery"):
        store_settings = StoreSettings.get_solo()
        items = list(self)
        subtotal = sum((item["line_total"] for item in items), Decimal("0.00"))
        has_preorder = any(item["is_preorder"] for item in items)
        deposit_subtotal = sum((item["line_deposit"] for item in items), Decimal("0.00"))

        # Delivery fee is never invented; depends strictly on admin settings
        if fulfillment_method == "collection":
            delivery_fee = Decimal("0.00")
            delivery_fee_confirmed = True
        elif store_settings.delivery_fee_mode == StoreSettings.DELIVERY_FEE_FIXED:
            delivery_fee = quantize_mwk(store_settings.default_delivery_fee)
            delivery_fee_confirmed = True
        else:
            delivery_fee = Decimal("0.00")
            delivery_fee_confirmed = False

        total = quantize_mwk(subtotal + delivery_fee)
        deposit_due_now = quantize_mwk(deposit_subtotal + delivery_fee)

        return {
            "items": items,
            "item_count": sum(i["quantity"] for i in items),
            "subtotal": quantize_mwk(subtotal),
            "delivery_fee": delivery_fee,
            "delivery_fee_confirmed": delivery_fee_confirmed,
            "total": total,
            "has_preorder": has_preorder,
            "preorder_deposit_enabled": store_settings.preorder_deposit_enabled and has_preorder,
            "deposit_due_now": deposit_due_now,
            "balance_later": quantize_mwk(max(Decimal("0.00"), total - deposit_due_now)),
        }
