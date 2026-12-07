/** Plain words for a record's own fields: country names from ISO codes, priority bands. */

// ISO 3166-1 alpha-2 codes; names come from the browser (Intl.DisplayNames), so nothing is invented.
const CODES =
  "AD AE AF AG AL AM AO AR AT AU AZ BA BB BD BE BF BG BH BI BJ BN BO BR BS BT BW BY BZ CA CD CF CG CH CI CL CM CN CO CR CU CV CY CZ DE DJ DK DM DO DZ EC EE EG ER ES ET FI FJ FM FR GA GB GD GE GH GM GN GQ GR GT GW GY HK HN HR HT HU ID IE IL IN IQ IR IS IT JM JO JP KE KG KH KI KM KN KP KR KW KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MG MH MK ML MM MN MO MR MT MU MV MW MX MY MZ NA NE NG NI NL NO NP NR NZ OM PA PE PG PH PK PL PR PS PT PW PY QA RO RS RU RW SA SB SC SD SE SG SI SK SL SM SN SO SR SS ST SV SY SZ TD TG TH TJ TL TM TN TO TR TT TV TW TZ UA UG US UY UZ VA VC VE VN VU WS XK YE ZA ZM ZW".split(" ");

let names: Intl.DisplayNames | null = null;
export function countryName(code: string): string {
  try {
    names ??= new Intl.DisplayNames(undefined, { type: "region" });
    return names.of(code.toUpperCase()) ?? code;
  } catch {
    return code;
  }
}

/** Every country as {code, name}, sorted by name; `keep` is added if it is not in the list. */
export function countryOptions(keep?: string | null): { code: string; name: string }[] {
  const codes = keep && !CODES.includes(keep.toUpperCase()) ? [...CODES, keep.toUpperCase()] : CODES;
  return codes.map((code) => ({ code, name: countryName(code) })).sort((a, b) => a.name.localeCompare(b.name));
}

/** Priority is 1-9 and 1 is handled first: 1-3 High, 4-6 Normal, 7-9 Low. */
export type Band = "low" | "normal" | "high";
export const bandOf = (priority: number): Band => (priority <= 3 ? "high" : priority <= 6 ? "normal" : "low");
export const BAND_VALUE: Record<Band, number> = { high: 1, normal: 5, low: 9 };
export const BAND_LABEL: Record<Band, string> = { high: "High", normal: "Normal", low: "Low" };
export const priorityBand = (priority: number): string => (Number.isFinite(priority) ? BAND_LABEL[bandOf(priority)] : "");
