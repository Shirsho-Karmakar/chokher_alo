import type { PaymentSession } from "./api-types";

export type RazorpayResponse = {
  razorpay_order_id: string;
  razorpay_payment_id: string;
  razorpay_signature: string;
};

type Checkout = {
  open: () => void;
  close: () => void;
  on: (event: "payment.failed", handler: (response: { error?: { description?: string } }) => void) => void;
};
type CheckoutOptions = {
  key: string;
  order_id: string;
  amount: number;
  currency: string;
  name: string;
  description: string;
  prefill?: { name?: string; contact?: string; email?: string };
  theme: { color: string };
  modal: { animation: boolean; escape: boolean; ondismiss: () => void };
  handler: (response: RazorpayResponse) => Promise<void>;
};
declare global {
  interface Window { Razorpay?: new (options: CheckoutOptions) => Checkout; }
}

const SCRIPT_URL = "https://checkout.razorpay.com/v1/checkout.js";
let loading: Promise<void> | null = null;

export function loadRazorpay(): Promise<void> {
  if (typeof window.Razorpay === "function") return Promise.resolve();
  if (loading) return loading;
  loading = new Promise<void>((resolve, reject) => {
    const script = document.createElement("script");
    script.src = SCRIPT_URL;
    script.async = true;
    const timer = window.setTimeout(() => failed(), 15000);
    const clean = () => {
      window.clearTimeout(timer);
      script.onload = null;
      script.onerror = null;
    };
    const failed = () => {
      clean();
      script.remove();
      loading = null;
      reject(new Error("Razorpay could not load. Check your connection and allow Razorpay in your browser's site protections, then try again."));
    };
    script.onload = () => {
      if (typeof window.Razorpay !== "function") { failed(); return; }
      clean();
      loading = null;
      resolve();
    };
    script.onerror = failed;
    document.body.appendChild(script);
  });
  return loading;
}

export async function openRazorpayCheckout({ session, name, description, prefill, onSuccess, onFailure }: {
  session: PaymentSession;
  name: string;
  description: string;
  prefill?: CheckoutOptions["prefill"];
  onSuccess: (response: RazorpayResponse) => Promise<void>;
  onFailure?: (reason: "failed" | "dismissed" | "initialization_failed") => Promise<void>;
}): Promise<void> {
  await loadRazorpay();
  if (!/^rzp_(test|live)_\w+$/.test(session.key_id.trim()) || !session.provider_order_id?.startsWith("order_") || !Number.isSafeInteger(session.amount_subunits) || session.amount_subunits <= 0) {
    await onFailure?.("initialization_failed");
    throw new Error("The payment session is invalid. Refresh checkout and try again.");
  }
  if (session.expires_at && Date.parse(session.expires_at) <= Date.now()) {
    await onFailure?.("initialization_failed");
    throw new Error("This payment session has expired. Check the order in your account before trying again.");
  }
  return new Promise<void>((resolve, reject) => {
    let settled = false;
    let confirming = false;
    let checkout: Checkout;
    const fail = async (message: string, reason: "failed" | "dismissed" | "initialization_failed") => {
      if (settled || confirming) return;
      settled = true;
      try { checkout?.close(); } catch { /* Server finalization must still run. */ }
      try {
        await onFailure?.(reason);
        reject(new Error(message));
      } catch (error) {
        reject(error);
      }
    };
    try {
      checkout = new window.Razorpay!({
        key: session.key_id.trim(), order_id: session.provider_order_id,
        amount: session.amount_subunits, currency: session.currency,
        name, description, prefill, theme: { color: "#0b1f33" },
        // Avoid the blank animation stage before the provider's form appears.
        modal: {
          animation: false, escape: true,
          ondismiss: () => void fail(onFailure
            ? "Payment window closed. This payment attempt has failed. You can place a new order."
            : "Payment window closed. Retry payment to continue with the same order.", "dismissed"),
        },
        handler: async response => {
          if (settled || confirming) return;
          confirming = true;
          try { await onSuccess(response); settled = true; resolve(); }
          catch (error) { settled = true; reject(error); }
        },
      });
      checkout.on("payment.failed", response => void fail(response.error?.description || (onFailure
        ? "Payment failed. You can place a new order."
        : "Payment could not be completed. Retry payment to try again."), "failed"));
      checkout.open();
    } catch {
      void fail(onFailure
        ? "The payment window could not open. This payment attempt has failed. Please try again."
        : "The payment window could not open. Please try again.", "initialization_failed");
    }
  });
}
