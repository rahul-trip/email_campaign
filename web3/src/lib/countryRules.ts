/** Country rules in words, and how the platform's rules sit on top of a workspace's own (ADR 0044). */
import type { Schemas } from "../api/client";

export type Policy = Schemas["PolicyOut"];
export type Effective = Schemas["EffectivePolicyOut"];
export type Rule = Policy["rule"];
export type Source = NonNullable<Policy["allowed_provenance"]>[number];

/** Every rule, loosest first. */
export const RULES: [Rule, string][] = [
  ["allow", "Allow"],
  ["allow_with_footer", "Allow with footer"],
  ["consent_required", "Consent required"],
  ["block", "Block"],
];
export const SOURCES: [Source, string][] = [
  ["operator_given", "Given by you"],
  ["publicly_published", "Published by them"],
  ["api_database", "A business directory"],
  ["pattern_inferred", "Guessed from the company's format"],
  ["referral", "A referral"],
];
export const RULE_TONE: Record<string, string> = {
  allow: "text-good",
  allow_with_footer: "text-primary",
  consent_required: "text-attention",
  block: "text-error",
};

export const strictness = (rule: Rule) => RULES.findIndex(([value]) => value === rule);
const ruleName = (rule: Rule) => RULES.find(([value]) => value === rule)?.[1] ?? rule;
/** Staff and customers both read this, so it never says "you". */
export const sourceName = (source: string) => (source === "operator_given" ? "Given by the workspace" : (SOURCES.find(([value]) => value === source)?.[1] ?? source));

type Limits = Pick<Policy, "rule" | "requires_corporate_subscriber" | "allowed_provenance">;

/** One rule in a line: "Allow with footer · incorporated companies only · only addresses: A referral". */
export function describe(policy: Limits): string {
  const parts = [ruleName(policy.rule)];
  if (policy.requires_corporate_subscriber) parts.push("incorporated companies only");
  if (policy.allowed_provenance) parts.push(`only addresses: ${policy.allowed_provenance.map(sourceName).join(", ") || "none"}`);
  return parts.join(" · ");
}

/** Outbound's rules for this country put together: a workspace cannot be looser. Null when Outbound has none. */
export function floorOf(effective: Effective | undefined): Limits | null {
  const set = [effective?.platform, effective?.override].filter((p) => p != null);
  if (!set.length) return null;
  const lists = set.map((p) => p.allowed_provenance).filter((l) => l != null);
  return {
    rule: set.reduce((a, b) => (strictness(b.rule) > strictness(a.rule) ? b : a)).rule,
    requires_corporate_subscriber: set.some((p) => p.requires_corporate_subscriber),
    allowed_provenance: lists.length ? lists.reduce((a, b) => a.filter((s) => b.includes(s))) : null,
  };
}
