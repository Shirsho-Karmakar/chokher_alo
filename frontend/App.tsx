import { Component, lazy, Suspense, useEffect, type ReactNode } from "react";
import { Route, Routes, useLocation, useNavigationType } from "react-router-dom";
import Header from "./components/Header";
import Footer from "./components/Footer";
import AccountModeGuard from "./components/AccountModeGuard";
import { useSession } from "./components/SessionProvider";
import Home from "./pages/page";
import Shop from "./pages/shop/page";
import Product from "./pages/product/[sku]/page";
import NotFound from "./pages/not-found";
import { updateMetadata } from "./lib/metadata";
import { demoEnabled } from "./lib/demo-products";
import { initialData } from "./lib/initial-data";
import WholesaleVerificationPending from "./components/WholesaleVerificationPending";

const Login = lazy(() => import("./pages/login/page"));
const Wishlist = lazy(() => import("./pages/wishlist/page"));
const Cart = lazy(() => import("./pages/cart/page"));
const Checkout = lazy(() => import("./pages/checkout/page"));
const Prescription = lazy(() => import("./pages/prescription/page"));
const LensSelection = lazy(() => import("./components/LensSelection"));
const Account = lazy(() => import("./pages/account/page"));
const Orders = lazy(() => import("./pages/account/orders/page"));
const Order = lazy(() => import("./pages/account/orders/[orderNumber]/page"));
const TradeLogin = lazy(() => import("./pages/wholesale/login/page"));
const TradeDashboard = lazy(() => import("./pages/wholesale/dashboard/page"));
const TradeCatalogue = lazy(() => import("./pages/wholesale/catalogue/page"));
const TradeCart = lazy(() => import("./pages/wholesale/cart/page"));
const TradeCheckout = lazy(() => import("./pages/wholesale/checkout/page"));
const TradeProfile = lazy(() => import("./pages/wholesale/profile/page"));
const TradeOrders = lazy(() => import("./pages/wholesale/orders/page"));
const TradeOrder = lazy(() => import("./pages/wholesale/orders/[orderNumber]/page"));

class PageBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed
      ? <div className="container section"><p>This page could not be loaded.</p><button className="btn primary" onClick={() => window.location.reload()}>Reload page</button></div>
      : this.props.children;
  }
}

function NavigationEffects() {
  const { pathname, search } = useLocation();
  const navigation = useNavigationType();
  useEffect(() => {
    if (navigation !== "POP") window.scrollTo(0, 0);
  }, [pathname, navigation]);
  useEffect(() => {
    if (pathname.startsWith("/product/")) return;
    const path = pathname.replace(/\/$/, "") || "/";
    const titles: Record<string, string> = {
      "/": "Eyewear & Prescription Lenses", "/shop": "Shop eyewear", "/login": "Log in", "/signup": "Sign in",
      "/wishlist": "Wishlist", "/cart": "Bag", "/checkout": "Checkout", "/prescription": "Prescription",
      "/account": "Account", "/account/orders": "Orders", "/wholesale/login": "Wholesale login",
      "/wholesale/dashboard": "Trade dashboard", "/wholesale/catalogue": "Trade catalogue",
      "/wholesale/cart": "Trade cart", "/wholesale/checkout": "Trade checkout",
      "/wholesale/profile": "Trade profile", "/wholesale/orders": "Trade orders",
    };
    const params = new URLSearchParams(search);
    const page = Number(params.get("page") || "1");
    const canonical = window.location.origin + path + (path === "/shop" && page > 1 ? `?page=${page}` : "");
    const publicPage = path === "/" || (path === "/shop" && Number.isInteger(page) && page > 0 && Array.from(params.keys()).every(key => key === "page"));
    updateMetadata({ title: `${titles[path] || (path.includes("/orders/") ? "Order" : "Page not found")} | Chokher Alo`,
      canonical, robots: publicPage && !demoEnabled ? "index,follow" : "noindex,follow" });
  }, [pathname, search]);
  return null;
}

export default function App() {
  const location = useLocation();
  const { session, loading, error, refresh } = useSession();
  const identity = session?.authenticated ? `${session.account_mode}:${session.user?.id}` : "anonymous";
  if (session?.authenticated && session.account_mode === "wholesale" && !session.wholesale?.is_approved) {
    return <><NavigationEffects/><WholesaleVerificationPending/></>;
  }
  if (!session && initialData().wholesaleVerificationPending) {
    return <main className="wholesale-verification"><div className="wholesale-verification-card" role="status">
      {loading ? "Checking wholesale verification…" : <>Could not check account access. <button type="button" className="btn primary" onClick={() => void refresh(true)}>Try again</button></>}
    </div></main>;
  }
  return <div className="page-shell"><NavigationEffects /><Header /><main>
    {error && session?.authenticated && <div className="container form-message" role="status">{error} <button type="button" className="text-button" onClick={() => void refresh()}>Try again</button></div>}
    <PageBoundary key={`${location.pathname}:${identity}`}><AccountModeGuard>
      <Suspense fallback={<div className="container section"><div className="skeleton" style={{ minHeight: 280 }} /></div>}>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/shop" element={<Shop />} />
          <Route path="/product/:sku" element={<Product />} />
          <Route path="/product/:sku/lenses" element={<LensSelection />} />
          <Route path="/login" element={<Login />} />
          <Route path="/signup" element={<Login registration />} />
          <Route path="/wishlist" element={<Wishlist />} />
          <Route path="/cart" element={<Cart />} />
          <Route path="/checkout" element={<Checkout />} />
          <Route path="/prescription" element={<Prescription />} />
          <Route path="/account" element={<Account />} />
          <Route path="/account/orders" element={<Orders />} />
          <Route path="/account/orders/:orderNumber" element={<Order />} />
          <Route path="/wholesale/login" element={<TradeLogin />} />
          <Route path="/wholesale/dashboard" element={<TradeDashboard />} />
          <Route path="/wholesale/catalogue" element={<TradeCatalogue />} />
          <Route path="/wholesale/cart" element={<TradeCart />} />
          <Route path="/wholesale/profile" element={<TradeProfile />} />
          <Route path="/wholesale/checkout" element={<TradeCheckout />} />
          <Route path="/wholesale/orders" element={<TradeOrders />} />
          <Route path="/wholesale/orders/:orderNumber" element={<TradeOrder />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </Suspense>
    </AccountModeGuard></PageBoundary>
  </main><Footer /></div>;
}
