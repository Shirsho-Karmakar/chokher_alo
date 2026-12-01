import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { getSession } from "@/lib/api";
import type { SessionStatus } from "@/lib/api-types";
import { SESSION_CHANGED_EVENT, SESSION_STORAGE_KEY } from "@/lib/session-events";

type SessionContextValue = {
  session: SessionStatus | null;
  loading: boolean;
  error: string | null;
  expired: boolean;
  refresh: (invalidate?: boolean) => Promise<void>;
};
const SessionContext = createContext<SessionContextValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const [session, setSession] = useState<SessionStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expired, setExpired] = useState(false);
  const latestSession = useRef<SessionStatus | null>(null);
  const pending = useRef<Promise<void> | null>(null);
  const revision = useRef(0);

  const refresh = useCallback((invalidate = false): Promise<void> => {
    if (pending.current && !invalidate) return pending.current;
    const current = ++revision.current;
    const request = getSession().then(result => {
      if (current !== revision.current) return;
      if (result.authenticated) setExpired(false);
      else if (latestSession.current?.authenticated) setExpired(true);
      latestSession.current = result;
      setSession(result);
      setError(null);
    }).catch(() => {
      // A temporary connection error is not evidence that the user logged out.
      if (current === revision.current) setError("Could not refresh your account. Please try again.");
    }).finally(() => {
      if (current === revision.current) {
        pending.current = null;
        setLoading(false);
      }
    });
    pending.current = request;
    return request;
  }, []);

  useEffect(() => { void refresh(); }, [pathname, refresh]);
  useEffect(() => {
    const clearSession = (expired = false) => {
      // Logout and an authentication rejection invalidate the displayed login.
      // Invalidate in-flight reads so an old response cannot restore the login.
      ++revision.current;
      pending.current = null;
      const anonymous: SessionStatus = { ok: true, authenticated: false, account_mode: null, user: null, wholesale: null };
      latestSession.current = anonymous;
      setSession(anonymous);
      setLoading(false);
      setError(null);
      setExpired(expired);
    };
    const invalidate = (event: Event) => {
      if (event instanceof CustomEvent && event.detail === "signed_out") clearSession();
      else if (event instanceof CustomEvent && event.detail === "expired") clearSession(true);
      else void refresh(true);
    };
    const visible = () => { if (document.visibilityState === "visible") void refresh(); };
    const changed = (event: StorageEvent) => {
      if (event.key === SESSION_STORAGE_KEY && event.newValue?.startsWith("signed_out:")) clearSession();
      else if (event.key === SESSION_STORAGE_KEY && event.newValue?.startsWith("expired:")) clearSession(true);
      else if (event.key === SESSION_STORAGE_KEY || event.key === null) void refresh(true);
    };
    window.addEventListener(SESSION_CHANGED_EVENT, invalidate);
    window.addEventListener("storage", changed);
    window.addEventListener("focus", invalidate);
    document.addEventListener("visibilitychange", visible);
    return () => {
      window.removeEventListener(SESSION_CHANGED_EVENT, invalidate);
      window.removeEventListener("storage", changed);
      window.removeEventListener("focus", invalidate);
      document.removeEventListener("visibilitychange", visible);
    };
  }, [refresh]);

  const value = useMemo(() => ({ session, loading, error, expired, refresh }), [session, loading, error, expired, refresh]);
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession() {
  const context = useContext(SessionContext);
  if (!context) throw new Error("useSession requires SessionProvider.");
  return context;
}
