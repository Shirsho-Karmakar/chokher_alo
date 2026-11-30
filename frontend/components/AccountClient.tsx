
import { Link, useNavigate } from "react-router-dom";
import { useEffect, useRef, useState, type RefObject } from "react";
import { ApiError, logoutSession } from "@/lib/api";
import { customerName } from "@/lib/customer-name";
import { useSession } from "./SessionProvider";
import AddressBook from "./AddressBook";
import StockAlertsClient from "./StockAlertsClient";

function SignOutDialog({ busy, message, returnFocus, onCancel, onConfirm }: {
  busy: boolean;
  message: string | null;
  returnFocus: RefObject<HTMLButtonElement | null>;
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
      returnFocus.current?.focus({ preventScroll: true });
    };
  }, [returnFocus]);

  return <dialog ref={dialog} className="sign-out-dialog" aria-labelledby="sign-out-title" aria-busy={busy} onCancel={(event) => { event.preventDefault(); if (!busy) onCancel(); }}>
    <h2 id="sign-out-title">Are you sure you want to leave?</h2>
    <div className="form-actions">
      <button type="button" className="btn ghost" autoFocus disabled={busy} onClick={onCancel}>Cancel</button>
      <button type="button" className="btn danger-button" disabled={busy} onClick={onConfirm}>{busy ? "Signing out…" : "Sign out"}</button>
    </div>
    {message && <div className="form-message" role="alert">{message}</div>}
  </dialog>;
}

export default function AccountClient() {
  const navigate = useNavigate();
  const { session, loading, error, refresh } = useSession();
  const [message, setMessage] = useState<string | null>(null);
  const [confirmingSignOut, setConfirmingSignOut] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const signOutPending = useRef(false);
  const signOutButton = useRef<HTMLButtonElement>(null);

  async function signOut() {
    if (signOutPending.current) return;
    signOutPending.current = true;
    setSigningOut(true);
    setMessage(null);
    try {
      await logoutSession();
      navigate("/");
    } catch (e) {
      setMessage(e instanceof ApiError ? e.message : "Could not sign out. Please try again.");
    } finally {
      signOutPending.current = false;
      setSigningOut(false);
    }
  }

  if (loading) return <div className="skeleton" style={{minHeight: 380}}/>;
  if (error && !session) return <div className="empty-state">{error}<button className="btn ghost" onClick={() => void refresh()}>Try again</button></div>;
  if (!session?.authenticated) return <div className="empty-state">Sign in to manage your Chokher Alo account.<div className="form-actions" style={{justifyContent:"center"}}><Link className="btn primary" to="/login?next=/account">Sign in with phone</Link></div></div>;

  return <div className="account-stack">
    <div className="account-welcome">
      <div><div className="eyebrow">Signed in</div><h2>Welcome, {customerName(session.user)}</h2><p>Orders, prescriptions and delivery addresses in one place.</p></div>
    </div>
    <div className="dashboard-grid">
      <Link to="/account/orders" className="dashboard-card"><div className="category-kicker">Orders</div><div className="metric">Track</div><p>Order status, payment and delivery tracking.</p></Link>
      <Link to="/prescription" className="dashboard-card"><div className="category-kicker">Prescriptions</div><div className="metric">Manage</div><p>Upload prescriptions and see approved compatible lenses.</p></Link>
      <Link to="/wishlist" className="dashboard-card"><div className="category-kicker">Wishlist</div><div className="metric">Saved</div><p>Return to frames you liked.</p></Link>
    </div>
    <section className="account-section"><div className="section-heading simple"><div><div className="eyebrow">Delivery</div><h2>Saved addresses</h2><p>West Bengal addresses used during checkout.</p></div></div><AddressBook/></section>
    <section className="account-section"><div className="section-heading simple"><div><div className="eyebrow">Availability</div><h2>Stock alerts</h2><p>Active SMS/email notifications for products you are waiting for.</p></div></div><StockAlertsClient/></section>
    <div className="account-sign-out"><button ref={signOutButton} type="button" className="btn danger-button" onClick={() => { setMessage(null); setConfirmingSignOut(true); }}>Sign out</button></div>
    {confirmingSignOut && <SignOutDialog busy={signingOut} message={message} returnFocus={signOutButton} onCancel={() => setConfirmingSignOut(false)} onConfirm={() => void signOut()}/>}
  </div>;
}
