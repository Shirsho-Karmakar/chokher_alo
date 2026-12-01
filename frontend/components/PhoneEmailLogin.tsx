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

export default function PhoneEmailLogin({ wholesale, authAction }: { wholesale: boolean; authAction: RetailAuthAction }) {
  const [attempt, setAttempt] = useState<{ attempt_token: string; widget_url: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);
  const frame = useRef<HTMLIFrameElement>(null);
  const verifying = useRef(false);

  useEffect(() => {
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
  }, [wholesale, authAction, retry]);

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
    return () => { active = false; window.removeEventListener("message", receive); };
  }, [attempt, wholesale]);

  return <div>
    {!attempt && !error && <p role="status" className="helper">Loading phone verification…</p>}
    {attempt && !busy && !error && <iframe ref={frame} key={attempt.attempt_token} src={attempt.widget_url} title="Phone verification" style={{width: "100%", height: 100, border: 0}}/>}
    {busy && <p role="status" className="helper">Completing sign in…</p>}
    {error && <div role="alert" className="form-message">{error}<div className="form-actions"><button type="button" className="btn primary" onClick={() => setRetry(value => value + 1)}>Try again</button></div></div>}
  </div>;
}
