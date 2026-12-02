
import { useEffect, useRef, useState, type RefObject } from "react";
import { Link } from "react-router-dom";
import { ApiError, getCart, getProduct, publicCatalogueImageUrl, removeCartItem, updateCartQuantity } from "@/lib/api";
import type { Cart, CartItem } from "@/lib/api-types";
import { demoProducts } from "@/lib/demo-products";
import { money } from "@/lib/format";
import { notifyCartUpdated } from "@/lib/client-events";
import { MinusIcon, PlusIcon, TrashIcon } from "./Icons";

function RemoveItemDialog({ name, busy, error, returnFocus, fallbackFocus, onCancel, onConfirm }: {
  name: string;
  busy: boolean;
  error: string | null;
  returnFocus: RefObject<HTMLButtonElement | null>;
  fallbackFocus: RefObject<HTMLDivElement | null>;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      element?.close();
      document.body.style.overflow = previousOverflow;
      const target = returnFocus.current?.isConnected ? returnFocus.current : fallbackFocus.current;
      target?.focus({ preventScroll: true });
    };
  }, [returnFocus, fallbackFocus]);

  return <dialog ref={dialog} className="cart-remove-dialog" aria-labelledby="cart-remove-title" aria-describedby="cart-remove-question cart-remove-product" aria-busy={busy} onCancel={event => { event.preventDefault(); if (!busy) onCancel(); }}>
    <span className="cart-remove-symbol"><TrashIcon size={28}/></span>
    <h2 id="cart-remove-title">Remove from cart?</h2>
    <p id="cart-remove-question">Are you sure you want to remove this item from your cart?</p>
    <strong id="cart-remove-product">{name}</strong>
    {error && <div className="form-message" role="alert">{error}</div>}
    <div className="cart-remove-dialog-actions">
      <button type="button" className="btn ghost" autoFocus disabled={busy} onClick={onCancel}>Keep item</button>
      <button type="button" className="btn cart-confirm-remove" disabled={busy} onClick={onConfirm}>{busy ? "Removing…" : "Yes, remove"}</button>
    </div>
  </dialog>;
}

export default function CartClient() {
  const [cart, setCart] = useState<Cart | null>(null);
  const [images, setImages] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState<string | null>(null);
  const [authRequired, setAuthRequired] = useState(false);
  const [pendingItemId, setPendingItemId] = useState<number | null>(null);
  const [removingItem, setRemovingItem] = useState<CartItem | null>(null);
  const [removalError, setRemovalError] = useState<string | null>(null);
  const mutationPending = useRef(false);
  const removalTrigger = useRef<HTMLButtonElement>(null);
  const cartContent = useRef<HTMLDivElement>(null);

  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setMessage(null);
    getCart()
      .then((nextCart) => {
        if (!active) return;
        setCart(nextCart);
        void loadProductImages(nextCart);
      })
      .catch((error) => {
        if (!active) return;
        setAuthRequired(error instanceof ApiError && error.code === "authentication_required");
        setMessage(error instanceof ApiError ? error.message : "Your bag could not be loaded. Please try again.");
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [retry]);

  async function loadProductImages(nextCart: Cart) {
    const skus = Array.from(new Set(nextCart.items.map((item) => item.offer?.sku).filter((sku): sku is string => Boolean(sku))));
    const resolved = await Promise.allSettled(
      skus.map(async (sku) => {
        const demo = demoProducts.find((product) => product.sku === sku);
        if (demo?.primary_image?.url) return [sku, demo.primary_image.url] as const;
        const product = await getProduct(sku);
        return [sku, publicCatalogueImageUrl(product.primary_image?.url || product.images[0]?.url) || ""] as const;
      })
    );
    const next: Record<string, string> = {};
    resolved.forEach((result) => {
      if (result.status === "fulfilled" && result.value[1]) next[result.value[0]] = result.value[1];
    });
    setImages(next);
  }

  async function changeQuantity(itemId: number, quantity: number) {
    if (mutationPending.current || quantity < 1 || quantity > 10) return;
    mutationPending.current = true;
    setPendingItemId(itemId);
    setMessage(null);
    try {
      const nextCart = await updateCartQuantity(itemId, quantity);
      setCart(nextCart);
      notifyCartUpdated();
    } catch (error) {
      setMessage(error instanceof ApiError ? error.message : "Could not update quantity.");
    } finally {
      mutationPending.current = false;
      setPendingItemId(null);
    }
  }

  function askToRemove(item: CartItem, trigger: HTMLButtonElement) {
    if (mutationPending.current) return;
    removalTrigger.current = trigger;
    setRemovalError(null);
    setRemovingItem(item);
  }

  async function remove() {
    if (!removingItem || mutationPending.current) return;
    mutationPending.current = true;
    setPendingItemId(removingItem.id);
    setRemovalError(null);
    setMessage(null);
    try {
      const nextCart = await removeCartItem(removingItem.id);
      setCart(nextCart);
      setRemovingItem(null);
      notifyCartUpdated();
    } catch (error) {
      setRemovalError(error instanceof ApiError ? error.message : "Could not remove item. Please try again.");
    } finally {
      mutationPending.current = false;
      setPendingItemId(null);
    }
  }

  if (loading) return <div className="skeleton" style={{ minHeight: 340 }} />;
  if (!cart) {
    return (
      <div className="empty-state">
        <p role="alert">{message || "Your bag is unavailable."}</p>
        {!authRequired && <button type="button" className="btn primary" onClick={() => setRetry(value => value + 1)}>Try again</button>}
        <div className="form-actions" style={{ justifyContent: "center" }}>
          <Link className="btn primary" to={authRequired ? "/login?next=/cart" : "/shop"}>{authRequired ? "Sign in" : "Continue shopping"}</Link>
        </div>
      </div>
    );
  }

  return (
    <div className="cart-layout">
      <div ref={cartContent} tabIndex={-1} className="cart-content">
        {cart.items.length === 0 ? (
          <div className="empty-state">
            Your bag is empty.
            <div className="form-actions" style={{ justifyContent: "center" }}><Link className="btn primary" to="/shop">Shop eyewear</Link></div>
          </div>
        ) : (
          <div className="cart-items">
            {cart.items.map((item) => {
              const sku = item.offer?.sku || "";
              const image = images[sku];
              const name = item.offer?.name || item.item_type_label;
              return (
                <div className="cart-item" key={item.id} aria-busy={pendingItemId === item.id}>
                  <div className="cart-thumb">
                    {image ? <img src={image} alt={item.offer?.name || "Eyewear"} /> : <div className="cart-thumb-placeholder">CA</div>}
                  </div>
                  <div>
                    <h3>{item.offer?.name || item.item_type_label}</h3>
                    <p>{item.offer ? `${item.offer.colour}${item.offer.size ? ` · ${item.offer.size}` : ""}` : "Custom optical item"}</p>
                    {item.powered_configuration && (
                      <div className="cart-lens-details">
                        <p>{item.powered_configuration.lens?.package_label || item.powered_configuration.lens?.name || "Lens selection required"}</p>
                        <p>{item.powered_configuration.prescription ? `Prescription #${item.powered_configuration.prescription.id} · ${item.powered_configuration.prescription.status_label}` : "Zero power · no prescription needed"}</p>
                        <p>Frame {money(item.offer?.frame_price_including_gst ?? null)} · Lenses {item.powered_configuration.lens_quote_total_including_gst === null ? "Price after review" : money(item.powered_configuration.lens_quote_total_including_gst)}</p>
                        {item.powered_configuration.prescription && item.powered_configuration.state !== "configured" && <Link className="text-link" to="/prescription">Review prescription →</Link>}
                      </div>
                    )}
                    <div className="cart-item-actions">
                      {item.quantity_editable && (
                        <div className="cart-quantity" role="group" aria-label={`Quantity for ${name}`}>
                          <button type="button" aria-label={`Decrease quantity for ${name}`} disabled={pendingItemId !== null} onClick={event => item.quantity === 1 ? askToRemove(item, event.currentTarget) : void changeQuantity(item.id, item.quantity - 1)}><MinusIcon size={17}/></button>
                          <output aria-label={`Current quantity for ${name}`} aria-live="polite" aria-atomic="true">{item.quantity}</output>
                          <button type="button" aria-label={`Increase quantity for ${name}`} disabled={pendingItemId !== null || item.quantity >= 10} onClick={() => void changeQuantity(item.id, item.quantity + 1)}><PlusIcon size={17}/></button>
                        </div>
                      )}
                      <button type="button" className="cart-remove-button" aria-label={`Remove ${name} from cart`} title="Remove from cart" disabled={pendingItemId !== null} onClick={event => askToRemove(item, event.currentTarget)}><TrashIcon size={20}/></button>
                    </div>
                  </div>
                  <strong>{money(item.current_total_including_gst)}</strong>
                </div>
              );
            })}
          </div>
        )}
        {message && <div className="form-message" role="alert">{message}</div>}
        {cart.items.length > 0 && <div className="cart-continue"><Link className="text-link" to="/shop">← Continue shopping</Link></div>}
      </div>
      <aside className="summary-card">
        <h3>Order summary</h3>
        <div className="summary-row"><span>Subtotal</span><strong>{money(cart.totals.subtotal_including_gst)}</strong></div>
        <div className="summary-row"><span>Delivery</span><span>Calculated at checkout</span></div>
        <div className="summary-row total"><span>Total</span><span>{money(cart.totals.subtotal_including_gst)}</span></div>
        {cart.validation.issues.length > 0 && <div className="issue-list">{cart.validation.issues.map((issue, i) => <div className="issue" key={`${issue.code}-${i}`}>{issue.message}</div>)}</div>}
        {cart.validation.issues.some(issue => issue.code === "prescription_pending") && <button type="button" className="text-button" disabled={pendingItemId !== null} onClick={() => setRetry(value => value + 1)}>Refresh review status</button>}
        <div style={{ marginTop: 18 }}><Link className="btn primary block" aria-disabled={!cart.validation.checkout_ready || cart.items.length === 0 || pendingItemId !== null} to={cart.validation.checkout_ready && cart.items.length && pendingItemId === null ? "/checkout" : "#"}>Proceed to checkout</Link></div>
        <p className="helper">Custom prescription eyewear is non-refundable. Please review your prescription and lens configuration carefully before checkout.</p>
      </aside>
      {removingItem && <RemoveItemDialog name={removingItem.offer?.name || removingItem.item_type_label} busy={pendingItemId !== null} error={removalError} returnFocus={removalTrigger} fallbackFocus={cartContent} onCancel={() => setRemovingItem(null)} onConfirm={() => void remove()}/>}
    </div>
  );
}
