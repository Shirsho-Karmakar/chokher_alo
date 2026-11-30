import type { SessionStatus } from "./api-types";

export function customerName(user: SessionStatus["user"]) {
  return [user?.first_name, user?.last_name].filter(Boolean).join(" ").trim() || "Customer";
}
