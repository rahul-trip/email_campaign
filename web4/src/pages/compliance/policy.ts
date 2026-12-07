/** Country rules: the server's values in plain words, and the footer preview filled as the server fills it. */
import type { Schemas } from "../../api/client";
import { countryName } from "../records/fields";

export type Policy = Schemas["PolicyOut"];
export type Rule = Policy["rule"];
export type Provenance = NonNullable<Policy["allowed_provenance"]>[number];

export const RULES: readonly { value: Rule; label: string }[] = [
  { value: "allow", label: "Allowed" },
  { value: "allow_with_footer", label: "Allowed with footer" },
  { value: "consent_required", label: "Consent needed" },
  { value: "block", label: "Blocked" },
];
export const RULE_LABEL = Object.fromEntries(RULES.map((r) => [r.value, r.label])) as Record<Rule, string>;

/** Where an address came from (`Provenance` in outbound/domain/enums.py), in the order the dialog shows them. */
export const SOURCES: readonly { value: Provenance; label: string }[] = [
  { value: "operator_given", label: "You gave it" },
  { value: "publicly_published", label: "Published by the company" },
  { value: "api_database", label: "A data provider" },
  { value: "pattern_inferred", label: "Guessed from a pattern" },
  { value: "referral", label: "A referral" },
];

/** The placeholders the server fills (outbound/domain/footer.py::render_footer). */
export const PLACEHOLDERS = ["sender_legal_name", "postal_address", "registration_details", "contact_info", "data_source"] as const;
const SENDER_KEY: Record<string, string> = {
  sender_legal_name: "legal_name",
  postal_address: "postal_address",
  registration_details: "registration_details",
  contact_info: "contact_info",
};
/** With no address in hand the server says the address came from a directory (`DATA_SOURCE[API_DATABASE]`). */
const SAMPLE_SOURCE = "a professional business directory";

/**
 * The footer as the server would write it, or the server's own refusal when a sender field it needs
 * is blank ("the sender profile needs: legal_name"). Any other {word} is read from the profile as
 * that key, as the server does, so an unknown placeholder is refused too.
 */
export function previewFooter(template: string, sender: Record<string, unknown>, jobSeeker: boolean): { text: string; missing: string[] } {
  const profile = jobSeeker ? { ...sender, legal_name: sender.legal_name || sender.signature_name } : sender;
  const missing: string[] = [];
  const text = template.replace(/\{(\w+)\}/g, (_, name: string) => {
    if (name === "data_source") return SAMPLE_SOURCE;
    const key = SENDER_KEY[name] ?? name;
    const value = String(profile[key] ?? "").trim();
    if (!value && !missing.includes(key)) missing.push(key);
    return value;
  });
  // A seller's footer also gets the privacy page when the profile has one (footer.py::with_privacy).
  const privacy = String(sender.privacy_url ?? "").trim();
  const full = !jobSeeker && privacy && !text.includes(privacy) ? `${text}\nPrivacy: ${privacy}` : text;
  return { text: full, missing };
}

/** The server's message for a footer with a hole (footer.py::MissingProfileField). */
export const missingText = (missing: string[]) => `the sender profile needs: ${missing.join(", ")}`;

/** "ZZ" is the server's rule for a country it could not work out (domain/policies.py::UNKNOWN_COUNTRY). */
export const ruleCountry = (code: string): string => (code.toUpperCase() === "ZZ" ? "Country not known" : countryName(code));
