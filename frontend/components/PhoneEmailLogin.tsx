import { FormEvent, useEffect, useRef, useState } from "react";
import { ApiError, startPhoneEmail, verifyPhoneEmail } from "@/lib/api";
import type { RetailAuthAction } from "@/lib/api";

function returnPath(wholesale: boolean) {
  const next = new URLSearchParams(window.location.search).get("next");
  if (next && next.startsWith("/") && !next.startsWith("//") && !next.includes("\\") && !next.startsWith("/backend")) {
    if (wholesale ? next.startsWith("/wholesale/") : !next.startsWith("/wholesale")) return next;
  }
  return wholesale ? "/wholesale/dashboard" : "/account";
}

export default function PhoneEmailLogin({ wholesale, authAction }: { wholesale: boolean; authAction: RetailAuthAction }) {
  const [name, setName] = useState("");
  const [nameConfirmed, setNameConfirmed] = useState(false);
  const [attempt, setAttempt] = useState<{ attempt_token: string; widget_url: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);
  const frame = useRef<HTMLIFrameElement>(null);
  const verifying = useRef(false);
  const needsName = !wholesale && authAction === "signup";
  const ready = !needsName || nameConfirmed;

  useEffect(() => {
    if (!ready) return;
    let active = true;
    setAttempt(null);
    setError(null);
    setBusy(false);
    verifying.current = false;
    startPhoneEmail(wholesale, wholesale ? undefined : authAction).then(result => {
      if (active) setAttempt(result);
    }).catch(error => {
      if (active) setError(error instanceof ApiError ? error.message : "Phone sign in could not load. Please try again.");
    });
    return () => { active = false; };
  }, [ready, wholesale, authAction, retry]);

  useEffect(() => {
    if (!attempt) return;
    let active = true;
    function receive(event: MessageEvent) {
      if (event.origin !== window.location.origin || event.source !== frame.current?.contentWindow) return;
      if (event.data?.type === "chokher-alo:phone-email-error") {
        setError("Phone verification could not load. Check your connection and try again.");
        return;
      }
      if (event.data?.type !== "chokher-alo:phone-email" || typeof event.data.userJsonUrl !== "string" || verifying.current) return;
      verifying.current = true;
      setBusy(true);
      setError(null);
      verifyPhoneEmail(wholesale, attempt!.attempt_token, event.data.userJsonUrl, name.trim()).then(() => {
        if (active) window.location.assign(returnPath(wholesale));
      }).catch(error => {
        if (active) {
          setError(error instanceof ApiError ? error.message : "Could not complete sign in. Please try again.");
          setBusy(false);
        }
      });
    }
    window.addEventListener("message", receive);
    return () => { active = false; window.removeEventListener("message", receive); };
  }, [attempt, name, wholesale]);

  function confirmName(event: FormEvent) {
    event.preventDefault();
    const normalized = name.trim().replace(/\s+/g, " ");
    if (!normalized || Array.from(normalized).length > 150) return;
    setName(normalized);
    setNameConfirmed(true);
  }

  if (!ready) return <form onSubmit={confirmName}>
    <div className="field login-name"><label htmlFor="login-name">Full name</label><input id="login-name" name="full_name" autoComplete="name" required maxLength={150} value={name} onChange={event => setName(event.target.value)} placeholder="Your full name"/></div>
    <div className="form-actions"><button className="btn primary block" disabled={!name.trim()}>Continue</button></div>
  </form>;

  return <div>
    {needsName && <p className="helper">Continue as {name}. <button type="button" className="text-button" disabled={busy} onClick={() => setNameConfirmed(false)}>Change name</button></p>}
    {!attempt && !error && <p role="status" className="helper">Loading phone verification…</p>}
    {attempt && !busy && !error && <iframe ref={frame} key={attempt.attempt_token} src={attempt.widget_url} title="Phone verification" style={{width: "100%", height: 100, border: 0}}/>}
    {busy && <p role="status" className="helper">Completing sign in…</p>}
    {error && <div role="alert" className="form-message">{error}<div className="form-actions"><button type="button" className="btn primary" onClick={() => setRetry(value => value + 1)}>Try again</button></div></div>}
  </div>;
}
