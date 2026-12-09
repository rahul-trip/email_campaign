/** A person's own timezone: shown and filled in, never searched on. Names are IANA zones. */
export const COMMON_ZONES = [
  "Asia/Kolkata", "Europe/London", "Europe/Berlin", "Europe/Lisbon", "America/New_York",
  "America/Chicago", "America/Los_Angeles", "Asia/Dubai", "Asia/Singapore", "Australia/Sydney", "UTC",
];

/** The browser's zone, or "" when it does not say. */
export function browserZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "";
  } catch {
    return "";
  }
}

/** The common zones, with the person's own first when it is not among them. */
export const zoneOptions = (current: string) => [...new Set([current, ...COMMON_ZONES].filter(Boolean))];

/** The overlap choices, naming the zone when it is known. */
export const overlapOptions = (zone: string) => {
  const mine = zone || "my timezone";
  return ["", "No preference", `At least 4 hours with ${mine}`, `At least 2 hours with ${mine}`, zone ? `Same timezone as ${zone} (within 1 hour)` : "Same timezone (within 1 hour)"];
};
