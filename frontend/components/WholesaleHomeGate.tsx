import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useSession } from "./SessionProvider";

export default function WholesaleHomeGate() {
  const navigate = useNavigate();
  const { session } = useSession();
  useEffect(() => {
    if (session?.authenticated && session.account_mode === "wholesale") {
      navigate("/wholesale/catalogue", { replace: true });
    }
  }, [session, navigate]);
  return null;
}
