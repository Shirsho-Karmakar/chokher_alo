
import { useEffect, useState, type MouseEvent } from "react";
import { HeartIcon } from "./Icons";

const KEY = "chokher-alo-wishlist";

function getSaved(): string[] {
  if (typeof window === "undefined") return [];
  try {
    const value: unknown = JSON.parse(localStorage.getItem(KEY) || "[]");
    return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
  } catch { return []; }
}

export default function WishlistButton({ sku, className = "wishlist-button" }: { sku: string; className?: string }) {
  const [saved, setSaved] = useState(false);
  const [clickCount, setClickCount] = useState(0);
  useEffect(() => {
    const refresh = () => setSaved(getSaved().includes(sku));
    const changed = (event: StorageEvent) => { if (event.key === KEY || event.key === null) refresh(); };
    refresh();
    window.addEventListener("chokher-alo-wishlist", refresh);
    window.addEventListener("storage", changed);
    return () => {
      window.removeEventListener("chokher-alo-wishlist", refresh);
      window.removeEventListener("storage", changed);
    };
  }, [sku]);
  function toggle(e: MouseEvent) {
    e.preventDefault(); e.stopPropagation();
    const list = getSaved();
    const next = list.includes(sku) ? list.filter((item) => item !== sku) : [...list, sku];
    localStorage.setItem(KEY, JSON.stringify(next));
    setSaved(next.includes(sku));
    setClickCount(value => value + 1);
    window.dispatchEvent(new Event("chokher-alo-wishlist"));
  }
  return <button type="button" className={`${className} ${saved ? "active" : ""}`} onClick={toggle} aria-pressed={saved} aria-label={saved ? "Remove from wishlist" : "Save to wishlist"}>
    <span key={clickCount} className={`wishlist-heart ${clickCount ? "heart-clicked" : ""} ${saved ? "heart-saved" : ""}`} aria-hidden="true">
      <HeartIcon fill={saved ? "currentColor" : "none"}/>
    </span>
  </button>;
}

export { KEY as WISHLIST_KEY, getSaved as getWishlistSkus };
