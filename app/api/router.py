from fastapi import APIRouter

from app.api.vendor.router import vendor_router
from app.api.admin import (
    banners as admin_banners,
    categories as admin_categories,
    customers as admin_customers,
    dashboard as admin_dashboard,
    activity as admin_activity,
    finance as admin_finance,
    inventory as admin_inventory,
    orders as admin_orders,
    products as admin_products,
    product_images as admin_product_images,
    returns as admin_returns,
    reviews as admin_reviews,
    settings as admin_settings,
    vendors as admin_vendors,
    coupons as admin_coupons,
    notifications as admin_notifications,
    support as admin_support,
    content_management as admin_content_management,
    faqs as admin_faqs,
    auth as admin_auth,
)

from app.api.routes import (
    addresses,
    auth,
    cart,
    categories,
    chatbot,
    database,
    health,
    home,
    orders,
    notifications,
    products,
    profile,
    returns,
    reviews,
    wishlist,
    support,
    site_settings,
)


api_router = APIRouter()


# ============================================================
# Customer API routes
# ============================================================

api_router.include_router(health.router)
api_router.include_router(returns.router)
api_router.include_router(reviews.router)
api_router.include_router(database.router)
api_router.include_router(auth.router)
api_router.include_router(home.router)
api_router.include_router(products.router)
api_router.include_router(products.recently_viewed_router)
api_router.include_router(categories.router)
api_router.include_router(profile.router)
api_router.include_router(addresses.router)
api_router.include_router(wishlist.router)
api_router.include_router(cart.router)
api_router.include_router(orders.router)
api_router.include_router(notifications.router)
api_router.include_router(support.router)
api_router.include_router(site_settings.router)
api_router.include_router(vendor_router)
api_router.include_router(chatbot.router)

# ============================================================
# Admin API routes
# ============================================================

api_router.include_router(admin_dashboard.router)
api_router.include_router(admin_activity.router)
api_router.include_router(admin_banners.router)
api_router.include_router(admin_vendors.router)
api_router.include_router(admin_products.router)
api_router.include_router(admin_product_images.router)
api_router.include_router(admin_categories.router)
api_router.include_router(admin_customers.router)
api_router.include_router(admin_orders.router)
api_router.include_router(admin_inventory.router)
api_router.include_router(admin_reviews.router)
api_router.include_router(admin_finance.router)
api_router.include_router(admin_settings.router)
api_router.include_router(admin_returns.router)
api_router.include_router(admin_coupons.router)
api_router.include_router(admin_notifications.router)
api_router.include_router(admin_support.router)
api_router.include_router(admin_content_management.router)
api_router.include_router(admin_faqs.router)
api_router.include_router(admin_auth.router)