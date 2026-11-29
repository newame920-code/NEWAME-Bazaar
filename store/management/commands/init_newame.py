"""Initialize required categories, store settings, and customer trust pages for NEWAME Bazaar."""

from django.core.management.base import BaseCommand
from store.models import Category, InfoPage, StoreSettings


DEFAULT_CATEGORIES = [
    ("Electronics", "electronics", "bi-cpu", 1),
    ("Phones and Accessories", "phones-and-accessories", "bi-phone", 2),
    ("Fashion", "fashion", "bi-stars", 3),
    ("Shoes", "shoes", "bi-boot", 4),
    ("Bags", "bags", "bi-bag", 5),
    ("Beauty and Personal Care", "beauty-and-personal-care", "bi-droplet", 6),
    ("Home and Kitchen", "home-and-kitchen", "bi-house-heart", 7),
    ("Solar and Rechargeable Products", "solar-and-rechargeable-products", "bi-sun", 8),
    ("Accessories", "accessories", "bi-watch", 9),
    ("Other", "other", "bi-grid", 10),
]


DEFAULT_INFO_PAGES = [
    {
        "slug": "about",
        "title": "About NEWAME Bazaar",
        "summary": "Global Shopping. Local Convenience. Serving customers starting from Blantyre, Malawi.",
        "content": (
            "Welcome to NEWAME Bazaar — Global Shopping. Local Convenience.\n\n"
            "Based in Blantyre, Malawi, NEWAME Bazaar makes it easy and reliable to shop for quality everyday "
            "electronics, fashion, home essentials, solar products, and imported items priced clearly in Malawi Kwacha (MWK).\n\n"
            "We offer both ready-to-deliver items stocked locally in Malawi and transparent pre-order importing for items "
            "sourced from international suppliers.\n\n"
            "(Administrator note: You can edit this page anytime from the Admin Dashboard -> Pages.)"
        ),
    },
    {
        "slug": "contact",
        "title": "Contact Us",
        "summary": "Reach NEWAME Bazaar in Blantyre, Malawi.",
        "content": (
            "Need help choosing a product, checking delivery in Blantyre or across Malawi, or tracking an order?\n\n"
            "You can reach NEWAME Bazaar using the WhatsApp button or contact details configured in our store footer.\n\n"
            "Location: Blantyre, Malawi.\n\n"
            "(Administrator note: Set your real WhatsApp number, email, and social links in Admin Dashboard -> Store Settings.)"
        ),
    },
    {
        "slug": "faq",
        "title": "Frequently Asked Questions",
        "summary": "Answers to common questions about ordering, payments, and pre-orders.",
        "content": (
            "1. How do I place an order?\n"
            "Browse products, select your quantity, add items to your cart, and complete the simple checkout form.\n\n"
            "2. What is the difference between 'Available in Malawi' and 'Pre-order / importing'?\n"
            "Items marked 'Available in Malawi' are already in stock locally. Items marked 'Pre-order / importing' "
            "are sourced from overseas suppliers after your order is confirmed, and delivery times are estimates.\n\n"
            "3. How do I pay?\n"
            "You can pay online via PayChangu (when enabled) or follow the manual payment instructions for Airtel Money, "
            "TNM Mpamba, or Bank Transfer and submit your payment reference for verification.\n\n"
            "4. How do I track my order?\n"
            "Use the Track Order page with your Order Number and the Phone Number you used at checkout."
        ),
    },
    {
        "slug": "ordering-instructions",
        "title": "Ordering Instructions",
        "summary": "Step-by-step guide to ordering from NEWAME Bazaar.",
        "content": (
            "Step 1: Browse categories or use the search bar to find what you need.\n"
            "Step 2: Open the product page to check the MWK price, availability, and estimated delivery period.\n"
            "Step 3: Select your quantity and tap 'Add to Cart'.\n"
            "Step 4: Go to Checkout, enter your full name, phone number, delivery location, and choose Delivery or Collection in Blantyre.\n"
            "Step 5: Complete payment via the configured online checkout or submit your manual payment reference.\n"
            "Step 6: Track your order status anytime using your Order Number and Phone Number."
        ),
    },
    {
        "slug": "shipping-info",
        "title": "Shipping & Delivery Information",
        "summary": "Local delivery, Blantyre collection, and international pre-order timelines.",
        "content": (
            "Local In-Stock Orders:\n"
            "Items marked 'Available in Malawi' are dispatched or prepared for collection in Blantyre according to the product's estimated delivery period.\n\n"
            "Delivery Charges:\n"
            "Delivery charges depend on your delivery area or collection preference and are confirmed clearly with you rather than guessed.\n\n"
            "Pre-Order / Imported Items:\n"
            "Pre-order items are not currently in Malawi. Displayed delivery dates are estimates, and international shipping or customs clearance can occasionally cause delays. "
            "Orders must be confirmed before purchase from the supplier."
        ),
    },
    {
        "slug": "refund-policy",
        "title": "Refund & Cancellation Policy",
        "summary": "Clear guidelines for order cancellations and refunds.",
        "content": (
            "1. Unpaid Orders: Orders that have not yet been paid or confirmed can be cancelled anytime before payment verification.\n"
            "2. Pre-Orders: Once a pre-order has been confirmed and ordered from an overseas supplier, cancellations are subject to supplier cancellation terms.\n"
            "3. Damaged or Wrong Items: Please inspect your item on delivery or collection and contact us promptly if there is an issue.\n\n"
            "(Administrator note: Customize this policy in Admin Dashboard -> Pages to match your exact store terms.)"
        ),
    },
    {
        "slug": "privacy-policy",
        "title": "Privacy Policy",
        "summary": "How NEWAME Bazaar handles your order and contact information.",
        "content": (
            "NEWAME Bazaar collects only the information needed to process and deliver your order (such as your name, phone number, "
            "optional email address, and delivery location).\n\n"
            "We NEVER ask for or store your Airtel Money PIN, TNM Mpamba PIN, or debit/credit card details. "
            "Online payments are handled securely through the configured payment gateway.\n\n"
            "Your order details are protected and only accessible with your Order Number and matching Phone Number."
        ),
    },
    {
        "slug": "terms",
        "title": "Terms and Conditions",
        "summary": "Terms of using the NEWAME Bazaar online store.",
        "content": (
            "By placing an order on NEWAME Bazaar, you agree to provide accurate contact and delivery information.\n\n"
            "Prices are displayed in Malawi Kwacha (MWK). Manual payments remain unverified until our team confirms that funds have arrived.\n\n"
            "For pre-order products, delivery periods are estimates and orders are confirmed prior to supplier purchase.\n\n"
            "(Administrator note: Update these terms anytime from Admin Dashboard -> Pages.)"
        ),
    },
]


class Command(BaseCommand):
    help = "Initialize StoreSettings, default product categories, and editable customer info pages."

    def handle(self, *args, **options):
        StoreSettings.get_solo()

        for name, slug, icon, order in DEFAULT_CATEGORIES:
            Category.objects.get_or_create(
                slug=slug,
                defaults={"name": name, "icon": icon, "display_order": order},
            )

        for page_data in DEFAULT_INFO_PAGES:
            InfoPage.objects.get_or_create(
                slug=page_data["slug"],
                defaults={
                    "title": page_data["title"],
                    "summary": page_data["summary"],
                    "content": page_data["content"],
                },
            )

        self.stdout.write(
            self.style.SUCCESS("NEWAME Bazaar initialized: StoreSettings, 10 categories, and 8 info pages ready.")
        )
