from django.urls import path, re_path
from . import views

app_name = "storefront"
urlpatterns = [
    path("", views.document, {"page": "home"}, name="home"),
    re_path(r"^shop/?$", views.document, {"page": "shop"}, name="shop"),
    re_path(r"^product/(?P<sku>[^/]+)/?$", views.document, {"page": "product"}, name="product"),
    re_path(r"^product/(?P<sku>[^/]+)/lenses/?$", views.document, {"page": "lens_selection"}, name="lens_selection"),
    path("robots.txt", views.robots, name="robots"),
    path("sitemap.xml", views.sitemap, name="sitemap"),
]
for route, page in views.PRIVATE_PAGES.items():
    urlpatterns.append(re_path(r"^" + route + r"/?$", views.document, {"page": page}))
urlpatterns += [
    re_path(r"^account/orders/(?P<order_number>[^/]+)/?$", views.document, {"page": "order"}),
    re_path(r"^wholesale/orders/(?P<order_number>[^/]+)/?$", views.document, {"page": "trade_order"}),
]
