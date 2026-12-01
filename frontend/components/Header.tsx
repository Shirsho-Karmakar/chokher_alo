import { useSession } from "./SessionProvider";
import AnnouncementRotator from "./AnnouncementRotator";

import { Link, useNavigate } from "react-router-dom";
import { usePathname } from "@/lib/navigation";
import { useEffect, useState } from "react";

import {
  BagIcon,
  MenuIcon,
  SearchIcon,
  UserIcon,
  CloseIcon,
  HeartIcon
} from "./Icons";

import {
  getCartCount,
  getWholesaleCart,
  logoutSession
} from "@/lib/api";

import { CART_UPDATED_EVENT } from "@/lib/client-events";
import { customerAvatar } from "@/lib/customer-name";

const anonymousRetailNav = [
  ["Eyeglasses", "/shop?offer_type=frame_only"],
  ["Sunglasses", "/shop?offer_type=sunglasses"],
  ["Prescription", "/prescription"],
  ["Kids", "/shop?gender=kids"],
  ["Wholesale", "/wholesale/login"]
] as const;

const retailNav = [
  ["Eyeglasses", "/shop?offer_type=frame_only"],
  ["Sunglasses", "/shop?offer_type=sunglasses"],
  ["Prescription", "/prescription"],
  ["Kids", "/shop?gender=kids"]
] as const;

const wholesaleNav = [
  ["Lens catalogue", "/wholesale/catalogue"],
  ["Trade cart", "/wholesale/cart"],
  ["Orders", "/wholesale/orders"],
  ["Profile", "/wholesale/profile"]
] as const;

export default function Header() {
  const navigate = useNavigate();
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [cartCount, setCartCount] = useState(0);
  const { session } = useSession();
  const authenticated = session?.authenticated === true;
  const mode = session?.account_mode;
  const customerId = session?.user?.id;
  const wholesaleApproved = session?.wholesale?.is_approved === true;
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState(false);

  const wholesaleMode = authenticated && mode === "wholesale";
  const retailProfile = authenticated && !wholesaleMode ? customerAvatar(session?.user ?? null) : null;

  useEffect(() => {
    let active = true;

    async function refresh() {
      try {
        if (!active) return;

        if (!authenticated) {
          setCartCount(0);
          return;
        }

        try {
          if (
            mode === "wholesale" && wholesaleApproved
          ) {
            const cart = await getWholesaleCart();
            if (active) {
              setCartCount(
                cart.items.reduce(
                  (total, item) => total + item.boxes,
                  0
                )
              );
            }
          } else if (mode === "wholesale") {
            if (active) setCartCount(0);
          } else {
            const count = await getCartCount();
            if (active) setCartCount(count);
          }
        } catch {
          if (active) setCartCount(0);
        }
      } catch {
        if (active) {
          setCartCount(0);
        }
      }
    }

    void refresh();
    window.addEventListener(CART_UPDATED_EVENT, refresh);
    window.addEventListener("focus", refresh);

    return () => {
      active = false;
      window.removeEventListener(CART_UPDATED_EVENT, refresh);
      window.removeEventListener("focus", refresh);
    };
    // Session refreshes return new objects, even for the same customer. Depending
    // on that object makes a cart 401 -> session refresh -> cart 401 loop.
  }, [pathname, authenticated, mode, customerId, wholesaleApproved]);

  useEffect(() => {
    if (!open) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }

    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = previous;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  async function signOut() {
    if (signingOut) return;
    setSigningOut(true);
    setSignOutError(false);
    try {
      await logoutSession();
      navigate(wholesaleMode ? "/wholesale/login" : "/");
    } catch {
      setSignOutError(true);
      setSigningOut(false);
      return;
    }
    setSigningOut(false);
  }

  const navItems = wholesaleMode
    ? wholesaleNav
    : authenticated
      ? retailNav
      : anonymousRetailNav;

  const accountHref = authenticated
    ? wholesaleMode
      ? "/wholesale/dashboard"
      : "/account"
    : "/login";

  const cartHref = wholesaleMode ? "/wholesale/cart" : "/cart";
  const searchHref = wholesaleMode ? "/wholesale/catalogue" : "/shop";
  const logoHref = wholesaleMode ? "/wholesale/catalogue" : "/";

  return (
    <>
      <AnnouncementRotator wholesale={wholesaleMode} />

      <header className="header">
        <div className="header-main">
          <Link to={logoHref} className="brand" aria-label="Chokher Alo home">
            <span className="brand-mark"><span /></span>
            <span className="brand-name">CHOKHER ALO</span>
          </Link>

          <nav className="nav" aria-label="Primary navigation">
            {navItems.map(([label, href]) => (
              <Link key={label} to={href}>{label}</Link>
            ))}
          </nav>

          <div className="header-actions">
            {signOutError && <span role="alert">Could not sign out. Please try again.</span>}
            <form className="search-compact" action={searchHref}>
              <SearchIcon size={17} />
              <input
                name="q"
                aria-label="Search catalogue"
                placeholder={wholesaleMode ? "Search trade lenses" : "Search frames"}
              />
            </form>

            <Link className="icon-button search-mobile" to={searchHref} aria-label="Search">
              <SearchIcon />
            </Link>

            {!wholesaleMode && (
              <Link className="icon-button heart-link" to="/wishlist" aria-label="Wishlist">
                <HeartIcon />
              </Link>
            )}

            <Link
              className={`${retailProfile ? "header-account-link" : "icon-button"} ${authenticated ? "signed-in" : ""}`}
              to={accountHref}
              aria-label={retailProfile ? `Profile for ${retailProfile.firstName}` : (wholesaleMode ? "Wholesale account" : "Account")}
              title={retailProfile ? `Profile for ${retailProfile.firstName}` : undefined}
            >
              {retailProfile ? <>
                <span className="header-account-avatar" style={{ backgroundColor: retailProfile.colour }} aria-hidden="true">
                  {retailProfile.initials || <UserIcon size={17} />}
                </span>
                <span className="header-account-name">{retailProfile.firstName}</span>
              </> : <UserIcon />}
            </Link>

            <Link
              className="icon-button cart-icon"
              to={cartHref}
              aria-label={wholesaleMode ? "Trade cart" : "Bag"}
            >
              <BagIcon />
              {cartCount > 0 && <span className="count-badge">{cartCount}</span>}
            </Link>

            {wholesaleMode && (
              <button
                className="btn ghost"
                type="button"
                disabled={signingOut}
                onClick={() => void signOut()}
              >
                {signingOut ? "Signing out..." : "Sign out"}
              </button>
            )}

            <button
              className="icon-button mobile-menu"
              type="button"
              aria-label="Open menu"
              aria-expanded={open}
              onClick={() => setOpen(true)}
            >
              <MenuIcon />
            </button>
          </div>
        </div>
      </header>

      {open && (
        <div className="modal-backdrop mobile-menu-backdrop" onClick={() => setOpen(false)}>
          <div
            className="mobile-drawer"
            role="dialog"
            aria-modal="true"
            aria-label="Navigation"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="modal-head">
              <strong>CHOKHER ALO</strong>
              <button
                className="icon-button"
                type="button"
                aria-label="Close menu"
                onClick={() => setOpen(false)}
              >
                <CloseIcon />
              </button>
            </div>

            <form className="mobile-search" action={searchHref}>
              <SearchIcon size={17} />
              <input
                name="q"
                aria-label="Search catalogue"
                placeholder={wholesaleMode ? "Search trade lenses" : "Search eyewear"}
              />
            </form>

            <div className="mobile-nav-links">
              {navItems.map(([label, href]) => (
                <Link key={label} to={href} onClick={() => setOpen(false)}>
                  {label}<span>→</span>
                </Link>
              ))}

              {!wholesaleMode && (
                <Link to="/wishlist" onClick={() => setOpen(false)}>
                  Wishlist<span>→</span>
                </Link>
              )}

              <Link to={accountHref} onClick={() => setOpen(false)}>
                {authenticated
                  ? wholesaleMode
                    ? "Trade account"
                    : retailProfile?.firstName
                  : "Log in"}
                <span>→</span>
              </Link>

              {wholesaleMode && (
                <button
                  className="btn ghost"
                  type="button"
                  disabled={signingOut}
                  onClick={() => void signOut()}
                >
                  {signingOut ? "Signing out..." : "Sign out"}
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
