import type { Pagination, ProductDetail, ProductSummary } from "./api-types";

export type InitialData = {
  path?: string;
  search?: string;
  demoEnabled?: boolean;
  wholesaleVerificationPending?: boolean;
  product?: ProductDetail;
  catalogue?: { products: ProductSummary[]; pagination: Pagination };
};

let initial: InitialData | undefined;
export function initialData(): InitialData {
  if (initial) return initial;
  try {
    initial = JSON.parse(document.getElementById("storefront-data")?.textContent || "{}");
  } catch { initial = {}; }
  return initial!;
}

export function currentInitialData(): InitialData {
  const data = initialData();
  return data.path === window.location.pathname && data.search === window.location.search.slice(1) ? data : {};
}
