import type { SessionStatus } from "./api-types";

export function customerName(user: SessionStatus["user"]) {
  return [user?.first_name, user?.last_name].filter(Boolean).join(" ").trim() || "Customer";
}

const avatarColours = [
  "#deeee5", "#f9e4d5", "#e9e4f7", "#ddeef8",
  "#f6e1e7", "#f5edcd", "#deeeeb", "#e7eafa",
];

export function customerAvatar(user: SessionStatus["user"]) {
  const names = [user?.first_name, user?.last_name].filter(Boolean).join(" ").trim().split(/\s+/).filter(Boolean);
  const firstName = user?.first_name?.trim().split(/\s+/)[0] || "Customer";
  const initials = names.length
    ? [Array.from(names[0])[0], ...(names.length > 1 ? [Array.from(names[names.length - 1])[0]] : [])].join("").toUpperCase()
    : "";
  // Give each account a consistent pastel; refreshing or editing a name must
  // not reshuffle its colour. No personal data is stored in the browser.
  let hash = 0;
  for (const character of String(user?.id ?? "customer")) {
    hash = (Math.imul(hash, 31) + character.charCodeAt(0)) >>> 0;
  }
  return { firstName, initials, colour: avatarColours[hash % avatarColours.length] };
}
