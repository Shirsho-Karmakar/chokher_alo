import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { logoutSession } from "@/lib/api";
import { useSession } from "./SessionProvider";
import { UserIcon } from "./Icons";

export default function WholesaleVerificationPending() {
  const { session, error, refresh } = useSession();
  const [checking, setChecking] = useState(false);
  const [checked, setChecked] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [signOutError, setSignOutError] = useState(false);
  const navigate = useNavigate();
  const { pathname } = useLocation();
  useEffect(() => {
    if (pathname !== "/wholesale/dashboard") navigate("/wholesale/dashboard", { replace: true });
  }, [pathname, navigate]);

  async function checkStatus() {
    setChecking(true);
    await refresh(true);
    setChecked(true);
    setChecking(false);
  }

  async function signOut() {
    setSigningOut(true);
    setSignOutError(false);
    try {
      await logoutSession();
      navigate("/wholesale/login", { replace: true });
    } catch {
      setSignOutError(true);
      setSigningOut(false);
    }
  }

  const status = session?.wholesale?.status;
  const restricted = status === "suspended" || status === "rejected";
  return <main className="wholesale-verification">
    <div className="wholesale-verification-brand">CHOKHER ALO <span>WHOLESALE</span></div>
    <section className="wholesale-verification-card" aria-labelledby="verification-title">
      <div className="wholesale-verification-symbol" aria-hidden="true"><UserIcon size={28}/></div>
      <span className="wholesale-verification-badge">{restricted ? "Verification required" : "Verification pending"}</span>
      <h1 id="verification-title">One call to<br/>get started.</h1>
      <p>Call <strong>7001613061</strong> from your registered mobile number to request wholesale verification. Your wholesale access will be enabled after our team approves your account.</p>
      <div className="wholesale-verification-number"><span>Registered mobile number</span><strong>{session?.user?.phone_number}</strong></div>
      <a className="btn primary block" href="tel:+917001613061">Call 7001613061 <span aria-hidden="true">↗</span></a>
      <button type="button" className="btn ghost block" onClick={() => void checkStatus()} disabled={checking || signingOut}>{checking ? "Checking verification…" : "Check verification status"}</button>
      {error ? <p className="form-message" role="alert">Could not check your verification status. Please try again.</p> : checked && <p className="helper" role="status">Your number is still awaiting approval. Please call us to complete verification.</p>}
      {signOutError && <p className="form-message" role="alert">Could not sign out. Please try again.</p>}
      <button type="button" className="text-button wholesale-verification-signout" onClick={() => void signOut()} disabled={signingOut || checking}>{signingOut ? "Signing out…" : "Sign out"}</button>
    </section>
    <p className="wholesale-verification-footnote">Wholesale access is reviewed by the Chokher Alo team.</p>
  </main>;
}
