import { useEffect, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { ApiError, addLensedItem, addStandardItem, getLensPackages, getPrescriptions, getProduct, publicCatalogueImageUrl } from "@/lib/api";
import type { LensPackage, Prescription, ProductDetail } from "@/lib/api-types";
import { money } from "@/lib/format";
import { notifyCartUpdated } from "@/lib/client-events";
import { updateMetadata } from "@/lib/metadata";
import { useSession } from "./SessionProvider";
import PowerEntry from "./PowerEntry";
import PrescriptionValues from "./PrescriptionValues";

const families = [
  { id: "power", title: "With power", description: "Positive, negative or cylindrical power", symbol: "+ / −" },
  { id: "zero", title: "Zero power", description: "Blue-light filtering lenses for screen use", symbol: "0" },
  { id: "multifocal", title: "Progressive / Bifocals", description: "Near and distance powers in one pair", symbol: "↕" },
  { id: "frame", title: "Frame only", description: "Frame without lenses", symbol: "○" },
] as const;
const options: Record<string, Array<{ id: string; title: string; description: string }>> = {
  power: [
    { id: "anti_glare", title: "Anti-glare", description: "Lenses with an anti-reflective coating." },
    { id: "blue_cut", title: "Blue ray cut", description: "Powered lenses with blue-light filtering." },
  ],
  zero: [
    { id: "blue_cut", title: "Blue cut lenses", description: "Blue-light filtering without prescription power." },
    { id: "anti_glare", title: "Anti-glare", description: "Zero-power lenses with an anti-reflective coating." },
  ],
  multifocal: [
    { id: "bifocal_d", title: "Regular Bifocal D", description: "Distance and reading powers with a D-shaped reading segment." },
    { id: "bifocal_kt", title: "Circular Bifocal KT", description: "Distance and reading powers with a circular reading segment." },
    { id: "progressive_anti_glare", title: "Anti-glare Progressive", description: "Near-to-distance vision with an anti-reflective coating." },
    { id: "progressive_blue_cut", title: "Blue ray cut Progressive", description: "Progressive lenses with blue-light filtering." },
  ],
};

export default function LensSelection() {
  const { sku = "" } = useParams();
  const [search, setSearch] = useSearchParams();
  const { session, loading: sessionLoading } = useSession();
  const [product, setProduct] = useState<ProductDetail | null>(null);
  const [packages, setPackages] = useState<LensPackage[]>([]);
  const [prescriptions, setPrescriptions] = useState<Prescription[]>([]);
  const [loading, setLoading] = useState(true);
  const [prescriptionsLoading, setPrescriptionsLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [prescriptionError, setPrescriptionError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);
  const saving = useRef(false);
  const query = search.toString();
  const family = families.find(item => item.id !== "frame" && item.id === search.get("type"));
  const selectedPackage = packages.find(item => item.lens_id === Number(search.get("lens_id")) && item.family === family?.id);
  const selectedPrescription = prescriptions.find(item => item.id === Number(search.get("prescription_id")));
  const returnPath = `/product/${encodeURIComponent(sku)}/lenses${query ? `?${query}` : ""}`;
  const loginHref = `/login?next=${encodeURIComponent(returnPath)}`;

  useEffect(() => {
    let active = true;
    setLoading(true);
    setMessage(null);
    Promise.all([getProduct(sku), getLensPackages(sku)]).then(([frame, lenses]) => {
      if (active) { setProduct(frame); setPackages(lenses); }
    }).catch(error => { if (active) setMessage(error instanceof Error ? error.message : "Could not load lens choices."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [sku, retry]);

  useEffect(() => {
    updateMetadata({ title: "Select lenses | Chokher Alo", robots: "noindex,follow", canonical: window.location.origin + window.location.pathname });
  }, [sku]);

  useEffect(() => {
    if (search.get("selection_key")) return;
    const next = new URLSearchParams(query);
    next.set("selection_key", crypto.randomUUID());
    setSearch(next, { replace: true });
  }, [query, search, setSearch]);

  useEffect(() => {
    if (search.get("type") || !search.get("lens_id")) return;
    const initialLens = packages.find(item => item.lens_id === Number(search.get("lens_id")));
    if (!initialLens) return;
    const next = new URLSearchParams(query);
    next.set("type", initialLens.family);
    setSearch(next, { replace: true });
  }, [packages, query, search, setSearch]);

  useEffect(() => {
    let active = true;
    if (!session?.authenticated || !selectedPackage || selectedPackage.family === "zero") return;
    setPrescriptionsLoading(true);
    setPrescriptionError(null);
    getPrescriptions().then(items => { if (active) setPrescriptions(items); })
      .catch(error => { if (active) setPrescriptionError(error instanceof Error ? error.message : "Could not load saved prescriptions."); })
      .finally(() => { if (active) setPrescriptionsLoading(false); });
    return () => { active = false; };
  }, [session?.authenticated, selectedPackage?.lens_id, retry]);

  function choose(values: Record<string, string | null>) {
    if (saving.current) return;
    const next = new URLSearchParams(search);
    Object.entries(values).forEach(([key, value]) => { if (value === null) next.delete(key); else next.set(key, value); });
    next.set("selection_key", crypto.randomUUID());
    setMessage(null);
    setSearch(next);
  }

  async function add(frameOnly = false) {
    if (!product || saving.current) return;
    if (!session?.authenticated) { window.location.href = loginHref; return; }
    if (!frameOnly && (!selectedPackage || (selectedPackage.family !== "zero" && !selectedPrescription))) return;
    saving.current = true;
    setBusy(true);
    setMessage(null);
    try {
      if (frameOnly) await addStandardItem(sku, 1);
      else await addLensedItem(sku, selectedPackage!.lens_id, search.get("selection_key")!, selectedPackage!.family === "zero" ? undefined : selectedPrescription!.id);
      notifyCartUpdated();
      window.location.href = "/cart";
    } catch (error) {
      if (error instanceof ApiError && error.code === "authentication_required") { window.location.href = loginHref; return; }
      setMessage(error instanceof Error ? error.message : "Could not add your eyewear. Please try again.");
      saving.current = false;
      setBusy(false);
    }
  }

  function prescriptionSaved(prescription: Prescription) {
    setPrescriptions(items => [prescription, ...items]);
    choose({ prescription_id: String(prescription.id) });
  }

  if (loading) return <div className="container section"><div className="skeleton" style={{ minHeight: 420 }} /></div>;
  if (!product) return <div className="container section"><div className="empty-state" role="alert">{message || "Frame not found."}<div className="form-actions"><button type="button" className="btn primary" onClick={() => setRetry(value => value + 1)}>Try again</button></div></div></div>;
  const available = product.status === "available";
  const image = product.primary_image || product.images[0];
  const optionList = options[family?.id || ""] || [];

  return <div className="container lens-selection-page">
    <Link className="text-link" to={`/product/${encodeURIComponent(sku)}`}>← Back to frame</Link>
    <div className="section-heading"><div><div className="eyebrow">Make it yours</div><h1>Select lenses</h1><p>Choose how you would like to wear your frame.</p></div></div>
    <div className="lens-selection-layout">
      <aside className="lens-frame-summary">
        {image && <img src={publicCatalogueImageUrl(image.url)} alt={product.name} />}
        <h2>{product.name}</h2><p>{product.colour.name}{product.size ? ` · ${product.size}` : ""}</p>
        <div className="summary-row"><span>Frame</span><strong>{money(product.selling_price_including_gst)}</strong></div>
        {selectedPackage && <><div className="summary-row"><span>{selectedPackage.label}</span><strong>{selectedPackage.is_estimate ? "From " : ""}{money(selectedPackage.price_including_gst)}</strong></div><div className="summary-row total"><span>{selectedPackage.is_estimate ? "Estimated total" : "Total"}</span><strong>{money(String(Number(product.selling_price_including_gst) + Number(selectedPackage.price_including_gst)))}</strong></div></>}
        <p className="helper">Prices include GST.{selectedPackage?.is_estimate ? " Final lens price is checked against your approved powers." : ""}</p>
      </aside>
      <section className="lens-selection-content" aria-label="Lens choices">
        {!available ? <div className="empty-state">This frame is {product.status_label.toLowerCase()}.</div> : <>
          <ol className="lens-progress" aria-label="Your progress"><li aria-current={!family ? "step" : undefined}>Lens type</li><li aria-current={family && !selectedPackage ? "step" : undefined}>Lens package</li><li aria-current={selectedPackage ? "step" : undefined}>Power & bag</li></ol>
          {!family && <div className="lens-type-grid">{families.map(item => <button key={item.id} type="button" className="lens-type-card" disabled={busy || sessionLoading || (item.id === "frame" ? !product.purchase_options.direct_purchase_allowed : !product.purchase_options.supports_powered_lenses)} aria-busy={item.id === "frame" && busy} onClick={() => item.id === "frame" ? void add(true) : choose({ type: item.id, lens_id: null, package: null })}>
            <span className="lens-type-symbol" aria-hidden="true">{item.symbol}</span><strong>{item.id === "frame" && busy ? "Adding…" : item.title}</strong><small>{item.description}</small><span className="lens-card-arrow" aria-hidden="true">→</span>
          </button>)}</div>}
          {family && !selectedPackage && <>
            <button type="button" className="text-button" disabled={busy} onClick={() => choose({ type: null, lens_id: null, package: null })}>← Change lens type</button>
            <h2>{family.title}</h2><p className="helper">{family.description}</p>
            <div className="lens-package-grid">{optionList.map(option => {
              const matches = packages.filter(item => item.family === family.id && item.package_type === option.id);
              const lowest = Math.min(...matches.map(item => Number(item.price_including_gst)));
              return <button type="button" className="lens-package-card" key={option.id} disabled={!matches.length} onClick={() => choose({ package: option.id, lens_id: matches.length === 1 ? String(matches[0].lens_id) : null })}>
                <strong>{option.title}</strong><small>{option.description}</small><span>{matches.length ? `From ${money(String(lowest))}` : "Currently unavailable"}</span>
              </button>;
            })}</div>
            {search.get("package") && <div className="lens-package-variants"><h3>Choose your lens</h3>{packages.filter(item => item.family === family.id && item.package_type === search.get("package")).map(item => <button type="button" key={item.lens_id} className="choice-button" onClick={() => choose({ lens_id: String(item.lens_id) })}><div><strong>{item.name}</strong><span>{item.is_estimate ? "From " : ""}{money(item.price_including_gst)}</span></div><span aria-hidden="true">→</span></button>)}</div>}
          </>}
          {selectedPackage && <>
            <button type="button" className="text-button" disabled={busy} onClick={() => choose({ lens_id: null, package: null })}>← Change lens package</button>
            <h2>{selectedPackage.label}</h2><p className="helper">{selectedPackage.name}</p>
            {sessionLoading ? <p role="status">Checking account…</p> : !session?.authenticated ? <div className="form-card"><h3>Log in to continue</h3><p>Your frame and lens choice will be kept when you return.</p><Link className="btn primary" to={loginHref}>Log in with phone</Link></div> : selectedPackage.family === "zero" ? <div className="form-card"><p>Zero-power lenses do not need a prescription.</p><button type="button" className="btn primary" disabled={busy} aria-busy={busy} onClick={() => void add()}>{busy ? "Adding…" : "Add to bag"}</button></div> : <>
              <h3>Add your power</h3>
              {prescriptionsLoading ? <p role="status">Loading saved prescriptions…</p> : <>
                {prescriptionError && <div className="form-message" role="alert">{prescriptionError} <button type="button" className="text-button" onClick={() => setRetry(value => value + 1)}>Try again</button></div>}
                {prescriptions.length > 0 && <div className="field"><label htmlFor="saved-powers">Use a saved prescription</label><select id="saved-powers" disabled={busy} value={selectedPrescription?.id || ""} onChange={event => choose({ prescription_id: event.target.value || null })}><option value="">Choose a prescription</option>{prescriptions.map(item => <option key={item.id} value={item.id}>Prescription #{item.id} · {item.status_label}</option>)}</select></div>}
                {selectedPrescription && <div className="form-card"><strong>Prescription #{selectedPrescription.id} · {selectedPrescription.status_label}</strong><PrescriptionValues prescription={selectedPrescription}/>{selectedPrescription.customer_review_message && <p>{selectedPrescription.customer_review_message}</p>}<p className="helper">{selectedPrescription.is_approved ? "We’ll check this lens against your approved powers before adding it." : "Your frame and lens selection can be saved in the bag. Checkout will be available once our team has checked your powers."}</p><button type="button" className="btn primary" disabled={busy || ["rejected", "clarification_required"].includes(selectedPrescription.status)} aria-busy={busy} onClick={() => void add()}>{busy ? "Adding…" : "Add to bag"}</button></div>}
                {!busy && <PowerEntry multifocal={selectedPackage.family === "multifocal"} onSaved={prescriptionSaved} />}
              </>}
            </>}
          </>}
        </>}
        {message && <div className="form-message" role="alert">{message}</div>}
      </section>
    </div>
  </div>;
}
