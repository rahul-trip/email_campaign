/**
 * What a decision card shows in its four fixed slots, read only from what the API really gives. A
 * fact the server does not hold as a field (a company's size or stage, a salary) is `null`, and
 * the card says "Not known": a card never invents a value to fill a slot.
 */
import type { Schemas } from "../api/client";
import type { Mode } from "../mode/dictionary";
import type { StatusKind } from "../ui/badges";
import { criteriaOf, tally } from "./criteria";

export type Company = Schemas["CompanyOut"];
export type ReviewItem = Schemas["ReviewItemOut"];

export type Slot = { label: string; value: string | null; status?: StatusKind };

/** How sure we are of an address, in the app's own statuses (valid, catch-all..., invalid). */
export function emailKind(status: string | undefined, skipped?: boolean): StatusKind {
  if (!status) return "unknown";
  if (skipped || status === "valid" || status === "catch_all_resolved") return "verified";
  if (status === "invalid") return "fail";
  return "check";
}

const EMAIL_WORD: Record<StatusKind, string> = {
  verified: "Verified",
  fail: "Invalid",
  check: "Needs check",
  unknown: "No address yet",
  pass: "Pass",
  working: "Working",
};

export function slotsFor(mode: Mode, labels: readonly [string, string, string, string], item: ReviewItem): Slot[] {
  const { company, contact, best_role: role } = item;
  const criteria = criteriaOf(company.research);
  const t = tally(criteria);
  const why = (company.research?.qualification as { why_now?: string } | undefined)?.why_now?.trim() || null;
  const signal = criteria.find((c) => c.kind === "signal" && c.verdict === "pass")?.text ?? why;
  const email = contact.emails.find((e) => e.is_primary) ?? contact.emails[0];
  const emailStatus = emailKind(email?.status, email?.verification_skipped);
  const fit = criteria.length ? `${t.pass} Pass · ${t.fail} Fail · ${t.unknown} Unknown` : null;

  if (mode === "job") {
    return [
      { label: labels[0], value: role?.title ?? null },
      { label: labels[1], value: role?.place ?? null },
      { label: labels[2], value: null },
      { label: labels[3], value: company.matching_roles != null ? `${company.matching_roles} matching open ${company.matching_roles === 1 ? "role" : "roles"}` : null },
    ];
  }
  return [
    { label: labels[0], value: null },
    { label: labels[1], value: signal },
    { label: labels[2], value: EMAIL_WORD[emailStatus], status: emailStatus },
    { label: labels[3], value: fit },
  ];
}

export const tallyOf = (company: Company) => {
  const criteria = criteriaOf(company.research);
  return criteria.length ? tally(criteria) : null;
};
