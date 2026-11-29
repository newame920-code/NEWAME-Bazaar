"""Context processors exposing store settings, categories, and cart summary."""

from .models import Category, InfoPage, StoreSettings
from .cart import Cart


def store_context(request):
    settings_obj = StoreSettings.get_solo()
    categories = Category.objects.all()
    info_pages = InfoPage.objects.all()
    cart = Cart(request)
    return {
        "store_settings": settings_obj,
        "nav_categories": categories,
        "footer_pages": info_pages,
        "cart_item_count": len(cart),
    }
