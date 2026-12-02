import { currentInitialData } from "@/lib/initial-data";
import { updateMetadata } from "@/lib/metadata";

import { useEffect, useRef, useState } from "react";
import { ApiError, addStandardItem, createStockAlert, getProduct, publicCatalogueImageUrl } from "@/lib/api";
import type { ProductDetail } from "@/lib/api-types";
import { demoEnabled, demoProductDetail } from "@/lib/demo-products";
import { money } from "@/lib/format";
import { ArrowIcon } from "./Icons";
import WishlistButton from "./WishlistButton";
import PincodeChecker from "./PincodeChecker";
import { notifyCartUpdated } from "@/lib/client-events";

export default function ProductClient({ sku, initialPrescriptionId, initialLensId }: { sku: string; initialPrescriptionId?: number; initialLensId?: number }) {
  const [product, setProduct] = useState<ProductDetail | null>(() => currentInitialData().product || (demoEnabled ? demoProductDetail(sku) : null));
  const [loading, setLoading] = useState(!product);
  const [message, setMessage] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const addInProgress = useRef(false);

  useEffect(() => {
    if (sku.startsWith("DEMO-")) { setLoading(false); return; }
    getProduct(sku).then(setProduct).catch((error) => {
      setMessage(error instanceof ApiError ? error.message : "Product could not be loaded.");
    }).finally(() => setLoading(false));
  }, [sku]);

  useEffect(() => {
    updateMetadata({
      title: product ? `${product.name} | Chokher Alo` : "Product | Chokher Alo",
      description: product?.description || "Eyewear and prescription-compatible lenses from Chokher Alo.",
      canonical: window.location.origin + window.location.pathname.replace(/\/$/, ""),
      image: product?.primary_image?.url,
      robots: product && !product.sku.startsWith("DEMO-") && !demoEnabled ? "index,follow" : "noindex,follow",
    });
  }, [product]);

  async function addFrame() {
    if (!product || addInProgress.current) return;
    setMessage(null);
    if (product.sku.startsWith("DEMO-")) {
      setMessage("This preview item is for design review only. Add the real product in Django Admin to enable checkout.");
      return;
    }
    if (product.status !== "available") {
      setMessage(`${product.name} is ${product.status_label.toLowerCase()} and cannot be added to the bag yet.`);
      return;
    }
    if (product.purchase_options.supports_powered_lenses || product.offer_type === "frame_only") {
      const query = new URLSearchParams();
      if (initialPrescriptionId) query.set("prescription_id", String(initialPrescriptionId));
      if (initialLensId) query.set("lens_id", String(initialLensId));
      window.location.href = `/product/${encodeURIComponent(product.sku)}/lenses${query.size ? `?${query}` : ""}`;
      return;
    }
    addInProgress.current = true;
    setAdding(true);
    try {
      await addStandardItem(product.sku, 1);
      notifyCartUpdated();
      window.location.href = "/cart";
    } catch (error) {
      if (error instanceof ApiError && error.code === "authentication_required") {
        window.location.href = `/login?next=${encodeURIComponent(`/product/${product.sku}`)}`;
        return;
      }
      setMessage(error instanceof ApiError ? error.message : "Could not add this frame. Please try again.");
    } finally {
      addInProgress.current = false;
      setAdding(false);
    }
  }

  if (loading) return <div className="container product-page"><div className="skeleton" style={{minHeight: 620}}/></div>;
  if (!product) return <div className="container product-page"><div className="empty-state">{message || "Product not found."}</div></div>;

  const images = product.images.length ? product.images : product.primary_image ? [product.primary_image] : [];

  return (
    <>
      <div className="container product-page">
        <div className="product-layout">
          <div className="product-gallery">
            {images.map((image) => <div className="gallery-item" key={image.id}><img src={publicCatalogueImageUrl(image.url)} alt={image.alt_text || product.name}/></div>)}
          </div>
          <aside className="product-panel">
            <div className="product-title-row"><div><div className="brand-line">{product.brand || "Chokher Alo"}</div><h1>{product.name}</h1></div><WishlistButton sku={product.sku} className="product-wishlist"/></div>
            <div className="price-row"><span className="price-current">{product.price_visible ? money(product.selling_price_including_gst) : product.status_label}</span>{product.mrp_including_gst && product.mrp_including_gst !== product.selling_price_including_gst && <span className="price-mrp">{money(product.mrp_including_gst)}</span>}</div>
            <div className="product-subtext">MRP inclusive of GST · {product.colour.name}{product.size ? ` · ${product.size}` : ""}</div>
            {product.description && <p style={{color: "var(--ink-soft)", fontSize: 13, lineHeight: 1.65}}>{product.description}</p>}

            <div className="product-choice-stack">
              {product.status === "available" && (product.purchase_options.direct_purchase_allowed || product.purchase_options.supports_powered_lenses) && <button type="button" className="choice-button" disabled={adding} aria-busy={adding} onClick={() => void addFrame()}><div><strong>{adding ? "Adding…" : "Add to bag"}</strong><span>{product.purchase_options.supports_powered_lenses || product.offer_type === "frame_only" ? "Choose your lenses in the next step." : "Add this item to your bag."}</span></div><ArrowIcon size={18}/></button>}
              {product.status !== "available" && <StockAlertButton sku={product.sku} productName={product.name} statusLabel={product.status_label}/>} 
            </div>

            {message && <div className="form-message" role="alert">{message}</div>}
            <PincodeChecker/>

            <div className="spec-list">
              <div className="spec-row"><span>Frame type</span><strong>{product.attributes.frame_type?.name || "—"}</strong></div>
              <div className="spec-row"><span>Shape</span><strong>{product.attributes.frame_shape?.name || "—"}</strong></div>
              <div className="spec-row"><span>Material</span><strong>{product.attributes.material?.name || "—"}</strong></div>
              <div className="spec-row"><span>Gender</span><strong>{product.gender_label}</strong></div>
              <div className="spec-row"><span>SKU</span><strong>{product.sku}</strong></div>
            </div>
          </aside>
        </div>
      </div>
    </>
  );
}

function StockAlertButton({ sku, productName, statusLabel }: { sku: string; productName: string; statusLabel: string }) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function subscribe() {
    if (sku.startsWith("DEMO-")) {
      setMessage("Preview items do not send stock alerts.");
      return;
    }
    setBusy(true);
    setMessage(null);
    try {
      const result = await createStockAlert(sku, "sms");
      setMessage(result.created ? `We’ll text you when ${productName} is available.` : "Your SMS stock alert is already active.");
    } catch (error) {
      if (error instanceof ApiError && error.code === "authentication_required") {
        window.location.href = `/login?next=${encodeURIComponent(`/product/${sku}`)}`;
        return;
      }
      setMessage(error instanceof ApiError ? error.message : "Could not create a stock alert.");
    } finally {
      setBusy(false);
    }
  }

  return <div className="availability-card"><div><strong>{statusLabel}</strong><span>Get an SMS when this item can be ordered.</span></div><button className="btn primary" type="button" disabled={busy} onClick={() => void subscribe()}>{busy ? "Saving…" : "Notify me"}</button>{message && <div className="form-message availability-message">{message}</div>}</div>;
}
