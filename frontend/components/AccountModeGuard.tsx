
import { useEffect } from "react";
import { Link, useLocation } from "react-router-dom";
import { usePathname } from "@/lib/navigation";
import { useSession } from "./SessionProvider";

function isWholesalePath(pathname: string) {
  return (
    pathname === "/wholesale" ||
    pathname.startsWith("/wholesale/")
  );
}

function isRetailPath(pathname: string) {
  return (
    pathname === "/" ||
    pathname === "/login" ||
    pathname === "/signup" ||
    pathname === "/shop" ||
    pathname.startsWith("/shop/") ||
    pathname === "/product" ||
    pathname.startsWith("/product/") ||
    pathname === "/prescription" ||
    pathname.startsWith("/prescription/") ||
    pathname === "/cart" ||
    pathname.startsWith("/cart/") ||
    pathname === "/checkout" ||
    pathname.startsWith("/checkout/") ||
    pathname === "/account" ||
    pathname.startsWith("/account/") ||
    pathname === "/wishlist" ||
    pathname.startsWith("/wishlist/")
  );
}

export default function AccountModeGuard({
  children
}: {
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const { search } = useLocation();
  const { session, loading, error, expired, refresh } = useSession();
  useEffect(() => {
    if (loading || !session) return;
    if (session.authenticated && session.account_mode === "wholesale" && isRetailPath(pathname)) {
      window.location.replace("/wholesale/catalogue");
    } else if (session.authenticated && session.account_mode === "retail" && isWholesalePath(pathname)) {
      window.location.replace("/");
    }
  }, [pathname, session, loading]);

  const publicPage = pathname === "/" || pathname.replace(/\/$/, "") === "/shop" || pathname.startsWith("/product/");
  const protectedPage = (
    ["/account", "/cart", "/checkout", "/prescription", "/wishlist"].some(
      path => pathname === path || pathname.startsWith(`${path}/`)
    ) || (isWholesalePath(pathname) && pathname !== "/wholesale/login")
  );

  if (loading && !publicPage) {
    return (
      <div
        className="container"
        style={{
          minHeight: "55vh",
          display: "grid",
          placeItems: "center"
        }}
      >
        <div className="eyebrow">
          Checking account access...
        </div>
      </div>
    );
  }

  if (protectedPage && error && !session) {
    return <div className="container section"><div className="empty-state" role="alert">{error}<div className="form-actions" style={{ justifyContent: "center" }}><button type="button" className="btn primary" onClick={() => void refresh()}>Try again</button></div></div></div>;
  }

  if (protectedPage && !session?.authenticated) {
    const login = isWholesalePath(pathname) ? "/wholesale/login" : "/login";
    const next = encodeURIComponent(pathname + search);
    return <div className="container section"><div className="empty-state" role="status"><p>{expired ? "Your session has ended. Log in to continue." : "Log in to access your account."}</p><div className="form-actions" style={{ justifyContent: "center" }}><Link className="btn primary" to={`${login}?next=${next}`}>Log in with phone</Link></div></div></div>;
  }

  if (session?.authenticated && (
    (session.account_mode === "wholesale" && isRetailPath(pathname)) ||
    (session.account_mode === "retail" && isWholesalePath(pathname))
  )) return null;

  return <>{children}</>;
}
