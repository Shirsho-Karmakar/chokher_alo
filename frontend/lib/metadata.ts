type Metadata = { title: string; description?: string; canonical: string; image?: string | null; robots: string };

export function updateMetadata(data: Metadata) {
  document.title = data.title;
  const entries: Array<["name" | "property", string, string]> = [
    ["name", "description", data.description || "Eyewear, sunglasses and prescription-compatible lenses for customers across West Bengal."],
    ["name", "robots", data.robots],
    ["property", "og:title", data.title],
    ["property", "og:description", data.description || "Eyewear from Chokher Alo."],
    ["property", "og:url", data.canonical],
    ["property", "og:image", new URL(data.image || "/products/frame-13.png", window.location.origin).href],
    ["property", "og:type", "website"],
    ["name", "twitter:card", "summary_large_image"],
    ["name", "twitter:title", data.title],
    ["name", "twitter:description", data.description || "Eyewear from Chokher Alo."],
    ["name", "twitter:image", new URL(data.image || "/products/frame-13.png", window.location.origin).href],
  ];
  for (const [attribute, key, value] of entries) {
    let tag = document.head.querySelector<HTMLMetaElement>(`meta[${attribute}="${key}"]`);
    if (!tag) { tag = document.createElement("meta"); tag.setAttribute(attribute, key); document.head.appendChild(tag); }
    tag.content = value;
  }
  let canonical = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]');
  if (!canonical) { canonical = document.createElement("link"); canonical.rel = "canonical"; document.head.appendChild(canonical); }
  canonical.href = data.canonical;
}
