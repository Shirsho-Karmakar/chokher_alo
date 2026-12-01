export const SESSION_CHANGED_EVENT = "chokher-alo-session-changed";
export const SESSION_STORAGE_KEY = "chokher-alo-session-refresh";

export function notifySessionChanged(reason: "changed" | "signed_out" | "expired" = "changed") {
  window.dispatchEvent(new CustomEvent(SESSION_CHANGED_EVENT, { detail: reason }));
  try {
    // Broadcast invalidation only. Never persist account data or credentials.
    localStorage.setItem(SESSION_STORAGE_KEY, `${reason}:${Date.now()}-${Math.random()}`);
  } catch { /* Sessions still work when browser storage is unavailable. */ }
}
