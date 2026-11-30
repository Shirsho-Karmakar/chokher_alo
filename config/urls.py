from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve
from apps.retail_orders.views import razorpay_webhook as retail_webhook
from apps.wholesale_orders.views import razorpay_webhook as wholesale_webhook
from apps.dashboard import views as dashboard_views


urlpatterns = [
    path("admin-dashboard", dashboard_views.overview, name="owner_dashboard"),
    path("admin-dashboard/", include("apps.dashboard.urls")),
    path("admin/", admin.site.urls),
    path("backend/", include("config.api_urls")),
    # Keep pre-proxy provider callbacks working through the transition.
    path("retail/payments/razorpay/webhook/", retail_webhook),
    path("api/wholesale/payments/razorpay/webhook/", wholesale_webhook),
]

if settings.DEBUG:
    urlpatterns += [re_path(r"^products/(?P<path>.*)$", serve, {
        "document_root": settings.BASE_DIR / "frontend" / "public" / "products",
    })]

urlpatterns += [path("", include("apps.storefront.urls"))]
handler404 = "apps.storefront.views.not_found"
