from copy import copy
from urllib.parse import urlencode

from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.html import strip_tags
from django.views.decorators.http import require_safe

from apps.catalog.querysets import public_product_offers
from apps.catalog.views import CatalogueQueryError, _serialize_offer_detail, catalogue_page
from apps.wholesale.permissions import has_approved_wholesale_access
from .assets import vite_assets

PRIVATE_PAGES = {
    "wishlist": "wishlist", "login": "login", "signup": "signup", "cart": "cart",
    "checkout": "checkout", "prescription": "prescription", "account": "account",
    "account/orders": "orders", "wholesale/login": "trade_login",
    "wholesale/dashboard": "trade_dashboard", "wholesale/catalogue": "trade_catalogue",
    "wholesale/cart": "trade_cart", "wholesale/profile": "trade_profile",
    "wholesale/checkout": "trade_checkout", "wholesale/orders": "trade_orders",
}
TITLES = {
    "lens_selection": "Select lenses",
    "home": "Eyewear & Prescription Lenses", "shop": "Shop eyewear",
    "wishlist": "Wishlist", "login": "Log in", "signup": "Sign in", "cart": "Bag",
    "checkout": "Checkout", "prescription": "Prescription", "account": "Account",
    "orders": "Orders", "order": "Order", "trade_login": "Wholesale login",
    "trade_dashboard": "Trade dashboard", "trade_catalogue": "Trade catalogue",
    "trade_cart": "Trade cart", "trade_profile": "Trade profile",
    "trade_checkout": "Trade checkout", "trade_orders": "Trade orders",
    "trade_order": "Trade order",
}
DESCRIPTION = "Eyewear, sunglasses and prescription-compatible lenses for customers across West Bengal."


def _document_context(request, page):
    path = request.path.rstrip("/") or "/"
    pending = request.user.is_authenticated and request.session.get('account_mode') == 'wholesale' and not has_approved_wholesale_access(request.user)
    return {
        "wholesale_verification_pending": pending,
        "page": page, "title": TITLES.get(page, "Page not found") + " | Chokher Alo",
        "description": DESCRIPTION, "canonical": request.build_absolute_uri(path),
        "image": request.build_absolute_uri("/products/frame-13.png"),
        "robots": "index,follow" if page in {"home", "shop", "product"} else "noindex,follow",
        "initial": {"path": request.path, "search": request.META.get("QUERY_STRING", ""),
                    **({"wholesaleVerificationPending": True} if pending else {}),
                    "demoEnabled": settings.STOREFRONT_DEMO_CATALOG},
        "assets": vite_assets(),
    }


def _render_document(request, context, *, status=200):
    response = render(request, "storefront/document.html", context, status=status)
    response["Cache-Control"] = "private, no-store"
    # Checkout can be reached by client navigation from any storefront document.
    # Keep Razorpay's cross-origin bank popup connected to its opening frame.
    # Admin responses, including admin 404s, retain Django's default policy.
    if request.path_info != "/admin" and not request.path_info.startswith("/admin/"):
        response["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
    return response


@require_safe
def document(request, page, sku=None, order_number=None):
    authenticated = request.user.is_authenticated
    mode = request.session.get("account_mode", "retail") if authenticated else None
    trade = page.startswith("trade_")
    if authenticated and mode == "wholesale" and not trade:
        return redirect("/wholesale/catalogue")
    if authenticated and mode == "retail" and trade:
        return redirect("/")
    if not authenticated and trade and page != "trade_login":
        return redirect("/wholesale/login?" + urlencode({"next": request.get_full_path()}))
    context = _document_context(request, page)
    status = 200
    if page == "product":
        offer = get_object_or_404(public_product_offers(), sku=sku)
        product = _serialize_offer_detail(request, offer)
        context.update(product=product, title=product["name"] + " | Chokher Alo",
                       description=strip_tags(product["description"] or DESCRIPTION)[:200])
        if product["primary_image"]:
            context["image"] = product["primary_image"]["url"]
        context["initial"]["product"] = product
    elif page in {"home", "shop"}:
        catalogue_request = request
        if page == "home":
            catalogue_request = copy(request)
            catalogue_request.GET = request.GET.copy()
            catalogue_request.GET.clear()
            catalogue_request.GET.update({"page_size": "8", "ordering": "newest", "offer_type": "frame_only"})
        try:
            catalogue = catalogue_page(catalogue_request)
            context["products"] = catalogue["products"]
            context["initial"]["catalogue"] = catalogue
            pagination = catalogue["pagination"]
            if page == "shop":
                query = request.GET.copy()
                context["pagination"] = pagination
                for direction, number in [("previous", pagination["page"] - 1), ("next", pagination["page"] + 1)]:
                    query["page"] = number
                    context[direction + "_url"] = "/shop?" + query.urlencode()
                if pagination["page"] > 1:
                    context["canonical"] += "?" + urlencode({"page": pagination["page"]})
                if any(key != "page" for key in request.GET):
                    context["robots"] = "noindex,follow"
        except CatalogueQueryError as exc:
            status = exc.status
            context.update(error=exc.message, robots="noindex,follow")
    if settings.STOREFRONT_DEMO_CATALOG:
        context["robots"] = "noindex,follow"
    return _render_document(request, context, status=status)


def not_found(request, exception=None):
    if request.path == "/backend" or request.path.startswith("/backend/"):
        from django.http import JsonResponse
        return JsonResponse({"ok": False, "error": {"code": "not_found", "message": "Not found."}}, status=404)
    if request.path.startswith(("/static/", "/products/")):
        return HttpResponse("Not found.", status=404, content_type="text/plain")
    context = _document_context(request, "not_found")
    return _render_document(request, context, status=404)


@require_safe
def robots(request):
    content = "User-agent: *\nDisallow: /backend/\nDisallow: /admin/\n"
    content += "Allow: /backend/catalogue/images/\nAllow: /backend/catalogue/products/\nAllow: /backend/catalogue/filters/\n"
    content += "Sitemap: " + request.build_absolute_uri(reverse("storefront:sitemap")) + "\n"
    return HttpResponse(content, content_type="text/plain")


@require_safe
def sitemap(request):
    from django.utils.xmlutils import SimplerXMLGenerator
    response = HttpResponse(content_type="application/xml")
    xml = SimplerXMLGenerator(response, "utf-8")
    xml.startDocument()
    xml.startElement("urlset", {"xmlns": "http://www.sitemaps.org/schemas/sitemap/0.9"})
    paths = ["/", "/shop"]
    if not settings.STOREFRONT_DEMO_CATALOG:
        paths += [reverse("storefront:product", kwargs={"sku": sku})
                  for sku in public_product_offers().values_list("sku", flat=True).distinct()]
    for path in paths:
        xml.startElement("url", {})
        xml.startElement("loc", {})
        xml.characters(request.build_absolute_uri(path))
        xml.endElement("loc")
        xml.endElement("url")
    xml.endElement("urlset")
    xml.endDocument()
    return response
