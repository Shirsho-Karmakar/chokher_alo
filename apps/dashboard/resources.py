"""Explicit owner-editable fields; operational records use their service actions."""
from dataclasses import dataclass
from apps.catalog import models as catalog
from apps.lenses import models as lenses
from apps.locations.models import ServiceablePincode
from apps.retail_orders.models import RetailCheckoutPolicy, StoreLocation


@dataclass(frozen=True)
class Resource:
    model: type
    title: str
    section: str
    fields: tuple
    columns: tuple
    search: tuple = ("name",)
    description: str = ""


RESOURCES = {
    "products": Resource(catalog.ProductDesign, "Product designs", "catalog", ("name", "supplier_model_number", "kind", "brand", "categories", "gender", "material", "frame_shape", "frame_type", "description", "status"), ("name", "kind", "status"), ("name", "supplier_model_number"), "Create a design, add its colour variants, then publish a priced offer."),
    "variants": Resource(catalog.ProductVariant, "Variants & stock", "catalog", ("design", "colour", "size_label", "supplier_variant_code", "lens_width_mm", "lens_height_mm", "frame_width_mm", "stock_mode", "stock_quantity", "manual_stock_status", "is_active"), ("physical_sku", "design", "stock_quantity", "is_active"), ("physical_sku", "design__name"), "Manage stock by colour and size. Active order reservations are protected when adjusting quantities."),
    "offers": Resource(catalog.ProductOffer, "Prices & offers", "catalog", ("variant", "offer_type", "mrp_including_gst", "selling_price_including_gst", "gst_rate", "status", "requires_prescription", "supports_powered_lenses", "is_active"), ("sku", "variant", "selling_price_including_gst", "status"), ("sku", "variant__design__name"), "Prices include GST. Existing order prices remain unchanged."),
    "images": Resource(catalog.ProductImage, "Product images", "catalog", ("variant", "offer", "image", "alt_text", "display_order", "is_primary"), ("variant", "alt_text", "is_primary"), ("alt_text", "variant__design__name"), "Upload product imagery and choose the primary image."),
    "brands": Resource(catalog.Brand, "Brands", "catalog", ("name", "is_active"), ("name", "is_active")),
    "categories": Resource(catalog.Category, "Categories", "catalog", ("name", "code", "is_active"), ("name", "code", "is_active")),
    "colours": Resource(catalog.Colour, "Colours", "catalog", ("name", "hex_value", "is_active"), ("name", "hex_value", "is_active")),
    "materials": Resource(catalog.Material, "Materials", "catalog", ("name", "is_active"), ("name", "is_active")),
    "shapes": Resource(catalog.FrameShape, "Frame shapes", "catalog", ("name", "is_active"), ("name", "is_active")),
    "frame-types": Resource(catalog.FrameType, "Frame types", "catalog", ("name", "is_active"), ("name", "is_active")),
    "lenses": Resource(lenses.LensSpecification, "Lens specifications", "lenses", ("offer", "vision_type", "refractive_index", "is_powered", "require_both_eyes", "selling_unit", "units_per_box", "coatings", "is_active"), ("offer", "vision_type", "is_active"), ("offer__sku", "offer__variant__design__name"), "Connect a lens offer to its vision type, index and coatings."),
    "lens-prices": Resource(lenses.LensPriceRule, "Lens pricing rules", "lenses", ("lens", "rule_type", "name", "amount_including_gst", "coating", "frame_type", "frame_shape", "material", "minimum_abs_sphere", "maximum_abs_sphere", "minimum_abs_cylinder", "maximum_abs_cylinder", "minimum_add_power", "maximum_add_power", "priority", "is_stackable", "is_active"), ("name", "rule_type", "amount_including_gst", "is_active")),
    "lens-ranges": Resource(lenses.LensPrescriptionRule, "Supported prescription ranges", "lenses", ("lens", "name", "minimum_sphere", "maximum_sphere", "minimum_cylinder", "maximum_cylinder", "minimum_add_power", "maximum_add_power", "axis_mode", "axis_tolerance_degrees", "supports_prism", "priority", "is_active"), ("name", "lens", "is_active")),
    "lens-axes": Resource(lenses.LensAllowedAxis, "Allowed lens axes", "lenses", ("rule", "axis"), ("rule", "axis"), ("rule__name",)),
    "vision-types": Resource(lenses.LensVisionType, "Vision types", "lenses", ("code", "name", "is_active"), ("name", "code", "is_active")),
    "indices": Resource(lenses.LensRefractiveIndex, "Refractive indices", "lenses", ("value", "display_name", "is_active"), ("display_name", "value", "is_active"), ("display_name",)),
    "coatings": Resource(lenses.LensCoating, "Lens coatings", "lenses", ("code", "name", "description", "is_active"), ("name", "code", "is_active")),
    "stores": Resource(StoreLocation, "Store & pickup locations", "settings", ("code", "name", "phone_number", "email", "address_line_1", "address_line_2", "locality", "landmark", "city", "state", "postal_code", "country", "is_active", "is_default_pickup", "pickup_instructions"), ("name", "city", "is_default_pickup", "is_active"), description="Set pickup addresses, contact details and customer instructions."),
    "checkout": Resource(RetailCheckoutPolicy, "Checkout & delivery fees", "settings", ("name", "delivery_fee_including_gst", "free_delivery_threshold_including_gst", "payment_reservation_minutes", "cancellation_window_hours", "pay_at_store_enabled", "cod_enabled", "is_active"), ("name", "delivery_fee_including_gst", "is_active"), description="Configure delivery charges and supported payment methods. Cancellation remains subject to the storefront's launch policy."),
    "delivery-areas": Resource(ServiceablePincode, "Delivery PIN codes", "settings", ("postal_code", "status", "state", "city", "district", "internal_notes"), ("postal_code", "city", "status"), ("postal_code", "city", "district"), "Choose where customers can receive deliveries."),
}

SECTIONS = {
    "catalog": ("Products & stock", "Keep your catalogue, imagery, availability and prices up to date."),
    "lenses": ("Lenses & pricing", "Manage lens options, supported prescriptions and price adjustments."),
    "settings": ("Store settings", "Manage pickup locations, delivery coverage and checkout policies."),
}
