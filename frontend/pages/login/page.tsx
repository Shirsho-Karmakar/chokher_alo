import PhoneLogin from "@/components/PhoneLogin";
import { Link, useLocation } from "react-router-dom";

export default function LoginPage({ registration = false }: { registration?: boolean }) {
  const { search } = useLocation();
  const next = new URLSearchParams(search).get("next");
  const suffix = next ? `?${new URLSearchParams({ next })}` : "";
  return <div className="auth-wrap">
    <div className="auth-art"><div><div className="eyebrow" style={{color: "#8fc6d5"}}>Retail account</div><h1>One number. Your orders, prescriptions and bag.</h1></div><p>{registration ? "Create your customer account to keep your bag, prescriptions and orders together." : "Welcome back. Log in with your registered mobile number to pick up where you left off."}</p></div>
    <div className="auth-panel"><div className="auth-card">
      <nav className="auth-mode-switch" aria-label="Customer access">
        <Link className={`btn ${registration ? "primary" : "ghost"}`} to={`/signup${suffix}`} aria-current={registration ? "page" : undefined}>Sign in</Link>
        <Link className={`btn ${registration ? "ghost" : "primary"}`} to={`/login${suffix}`} aria-current={!registration ? "page" : undefined}>Log in</Link>
      </nav>
      <h2>{registration ? "Create your account" : "Log in to your account"}</h2>
      <p>{registration ? "Enter your full name, then verify your Indian mobile number." : "Verify the mobile number already registered with your account."}</p>
      <PhoneLogin key={registration ? "signup" : "login"} authAction={registration ? "signup" : "login"}/>
      <p className="auth-switch-prompt">{registration ? <>Already have an account? <Link to={`/login${suffix}`}>Log in.</Link></> : <>Not registered yet? <Link to={`/signup${suffix}`}>Sign in.</Link></>}</p>
      <div className="auth-note">By continuing, you agree to phone verification for your account.</div>
    </div></div>
  </div>;
}
