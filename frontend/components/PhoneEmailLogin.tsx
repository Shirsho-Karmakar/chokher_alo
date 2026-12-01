import { useEffect, useRef, useState } from "react";
import { ApiError, startPhoneEmail, verifyPhoneEmail } from "@/lib/api";
import type { RetailAuthAction } from "@/lib/api";

function returnPath(wholesale: boolean) {
  const next = new URLSearchParams(window.location.search).get("next");
  if (next && next.startsWith("/") && !next.startsWith("//") && !next.includes("\\") && !next.startsWith("/backend")) {
    if (wholesale ? next.startsWith("/wholesale/") : !next.startsWith("/wholesale")) return next;
  }
  return wholesale ? "/wholesale/dashboard" : "/account";
}

export function PhoneVerificationLoading() {
  return <div role="status" className="phone-verification-status">
    <span className="phone-verification-spinner" aria-hidden="true"/>
    <span>Loading phone verification…</span>
  </div>;
}

export default function PhoneEmailLogin({ wholesale, authAction }: { wholesale: boolean; authAction: RetailAuthAction }) {
  const [attempt, setAttempt] = useState<{ attempt_token: string; widget_url: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);
  const [ready, setReady] = useState(false);
  const frame = useRef<HTMLIFrameElement>(null);
  const verifying = useRef(false);

  useEffect(() => {
    let active = true;
    setAttempt(null);
    setError(null);
    setBusy(false);
    setReady(false);
    verifying.current = false;
    startPhoneEmail(wholesale, wholesale ? undefined : authAction).then(result => {
      if (active) setAttempt(result);
    }).catch(error => {
      if (active) setError(error instanceof ApiError ? error.message : "Phone sign in could not load. Please try again.");
    });
    return () => { active = false; };
  }, [wholesale, authAction, retry]);

  useEffect(() => {
    if (!attempt) return;
    let active = true;
    const timeout = window.setTimeout(() => {
      if (active) setError("Phone verification is taking too long to load. Please try again.");
    }, 15000);
    function receive(event: MessageEvent) {
      if (event.origin !== window.location.origin || event.source !== frame.current?.contentWindow) return;
      if (event.data?.type === "chokher-alo:phone-email-ready") {
        window.clearTimeout(timeout);
        setReady(true);
        return;
      }
      if (event.data?.type === "chokher-alo:phone-email-error") {
        window.clearTimeout(timeout);
        setError("Phone verification could not load. Check your connection and try again.");
        return;
      }
      if (event.data?.type !== "chokher-alo:phone-email" || typeof event.data.userJsonUrl !== "string" || verifying.current) return;
      verifying.current = true;
      window.clearTimeout(timeout);
      setBusy(true);
      setError(null);
      verifyPhoneEmail(wholesale, attempt!.attempt_token, event.data.userJsonUrl).then(() => {
        if (active) window.location.assign(returnPath(wholesale));
      }).catch(error => {
        if (active) {
          setError(error instanceof ApiError ? error.message : "Could not complete sign in. Please try again.");
          setBusy(false);
        }
      });
    }
    window.addEventListener("message", receive);
    return () => { active = false; window.clearTimeout(timeout); window.removeEventListener("message", receive); };
  }, [attempt, wholesale]);

  return <div>
    {!attempt && !error && <PhoneVerificationLoading/>}
    {attempt && !busy && !error && <div className="phone-verification-stage" aria-busy={!ready}>
      {!ready && <PhoneVerificationLoading/>}
      <iframe ref={frame} key={attempt.attempt_token} src={attempt.widget_url} title="Phone verification"
        className={`phone-verification-frame${ready ? " is-ready" : ""}`} aria-hidden={!ready} inert={!ready} tabIndex={ready ? 0 : -1}/>
    </div>}
    {busy && <p role="status" className="helper">Completing sign in…</p>}
    {error && <div role="alert" className="form-message">{error}<div className="form-actions"><button type="button" className="btn primary" onClick={() => setRetry(value => value + 1)}>Try again</button></div></div>}
  </div>;
}
