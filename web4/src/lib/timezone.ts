/** A person's own timezone: shown and filled in, never searched on. Names are IANA zones. */
export const COMMON_ZONES = [
  "Asia/Kolkata", "Europe/London", "Europe/Berlin", "Europe/Lisbon", "America/New_York",
  "America/Chicago", "America/Los_Angeles", "Asia/Dubai", "Asia/Singapore", "Australia/Sydney", "UTC",
];

const ALIASES: Record<string, string> = {
  "asia/calcutta": "Asia/Kolkata", "asia/saigon": "Asia/Ho_Chi_Minh", "asia/katmandu": "Asia/Kathmandu",
  "asia/rangoon": "Asia/Yangon", "asia/dacca": "Asia/Dhaka", "europe/kiev": "Europe/Kyiv",
  "us/pacific": "America/Los_Angeles", "us/eastern": "America/New_York", "us/central": "America/Chicago",
  "us/mountain": "America/Denver", ist: "Asia/Kolkata",
};

/** The current IANA name for a zone or an old alias (Asia/Calcutta becomes Asia/Kolkata). */
export const canonicalZone = (name: string) => ALIASES[name.trim().toLowerCase()] ?? name.trim();

/** The browser's zone, or "" when it does not say. */
export function browserZone(): string {
  try {
    return canonicalZone(Intl.DateTimeFormat().resolvedOptions().timeZone || "");
  } catch {
    return "";
  }
}

/** The common zones, with the person's own first when it is not among them. */
export const zoneOptions = (current: string) => [...new Set([canonicalZone(current), ...COMMON_ZONES].filter(Boolean))];

/** The overlap choices, naming the zone when it is known. */
export const overlapOptions = (rawZone: string) => {
  const zone = canonicalZone(rawZone);
  const mine = zone || "my timezone";
  return ["", "No preference", `At least 4 hours with ${mine}`, `At least 2 hours with ${mine}`, zone ? `Same timezone as ${zone} (within 1 hour)` : "Same timezone (within 1 hour)"];
};

/** A saved overlap choice with any old zone name in it made current ("with Asia/Calcutta" becomes "with Asia/Kolkata"). */
export const canonicalOverlap = (text: string) => text.replace(/[A-Za-z]+\/[A-Za-z_]+/g, (z) => canonicalZone(z));
