/** What the two country-rules screens share: the form for one of Outbound's rules, and the preview of what the rules do to leads. */
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { client, ok, type Schemas } from "../api/client";
import { RULES, SOURCES, sourceName, type Policy, type Rule, type Source } from "../lib/countryRules";
import { Button, Callout, Checkbox, Field, Input, Problem, QueryState, Select, Textarea } from "../ui/compat";

type RuleIn = Schemas["PlatformRuleIn"];
type Impact = Schemas["RulesImpactOut"];

interface RuleDraft {
  code: string;
  rule: Rule;
  corporate: boolean;
  sources: Source[];
  footer: string;
  reviewer: string;
}

export const draftOf = (policy: Policy | null, code = ""): RuleDraft => ({
  code: policy?.country_code ?? code,
  rule: policy?.rule ?? "block",
  corporate: policy?.requires_corporate_subscriber ?? false,
  sources: policy?.allowed_provenance ?? [],
  footer: policy?.footer_template ?? "",
  reviewer: policy?.reviewed_by ?? "",
});

export const ruleBody = (d: RuleDraft): RuleIn => ({
  rule: d.rule,
  requires_corporate_subscriber: d.corporate,
  allowed_provenance: d.sources.length ? d.sources : null,
  footer_template: d.footer.trim() || null,
  reviewed_by: d.reviewer.trim() || null,
});

/** The fields of one rule. ``fixed``: the country is already chosen. */
export function RuleFields({ draft, onChange, fixed }: { draft: RuleDraft; onChange: (draft: RuleDraft) => void; fixed: boolean }) {
  const set = (changes: Partial<RuleDraft>) => onChange({ ...draft, ...changes });
  return (
    <div className="space-y-3">
      <Field label="Country" hint={fixed ? undefined : "Its two-letter code, for example FR."}>
        <Input value={draft.code} maxLength={2} disabled={fixed} onChange={(e) => set({ code: e.target.value.toUpperCase().replace(/[^A-Z]/g, "") })} placeholder="FR" className="w-20 font-mono uppercase" />
      </Field>
      <Field label="Rule">
        <Select value={draft.rule} onChange={(e) => set({ rule: e.target.value as Rule })}>
          {RULES.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
      </Field>
      <Checkbox label="Incorporated companies only" checked={draft.corporate} onChange={(corporate) => set({ corporate })} />
      <fieldset className="space-y-1.5">
        <legend className="mb-1 text-small font-medium">Only addresses from (none ticked: any)</legend>
        {SOURCES.map(([value]) => (
          <Checkbox key={value} label={sourceName(value)} checked={draft.sources.includes(value)} onChange={(on) => set({ sources: on ? [...draft.sources, value] : draft.sources.filter((s) => s !== value) })} />
        ))}
      </fieldset>
      <Field label="Footer" hint="Used when the customer has no footer of their own for this country.">
        <Textarea rows={3} maxLength={4000} value={draft.footer} onChange={(e) => set({ footer: e.target.value })} className="w-full font-mono text-label" placeholder="Footer text with {fields}" />
      </Field>
      <Field label="Reviewed by">
        <Input value={draft.reviewer} maxLength={200} onChange={(e) => set({ reviewer: e.target.value })} placeholder="Who checked this?" className="w-full" />
      </Field>
    </div>
  );
}

const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

function Effects({ impacts, names }: { impacts: Impact[]; names?: Map<string, string> }) {
  const touched = impacts.filter((i) => i.would_hold || i.would_cancel);
  if (!touched.length) return <Callout tone="good">No lead would be held and no approved email cancelled.</Callout>;
  return (
    <Callout tone="attention" title={names ? `${count(touched.length, "customer", "customers")} affected` : "What it does to their leads"}>
      <ul className="list-disc space-y-1 pl-4 text-small">
        {touched.map((i) => (
          <li key={i.workspace_id}>
            {names && <strong>{names.get(i.workspace_id) ?? i.workspace_id}: </strong>}
            {count(i.would_hold, "lead", "leads")} stopped, {i.would_cancel} of them with an approved email that is cancelled (
            {i.countries
              .filter((c) => c.would_hold)
              .map((c) => `${c.country_code} ${c.would_hold}`)
              .join(", ")}
            )
          </li>
        ))}
      </ul>
    </Callout>
  );
}

/** Each affected customer. ``forced``: as if the rules were mandatory; otherwise the rules as saved. */
export function PlatformImpact({ forced }: { forced: boolean }) {
  const impact = useQuery({ queryKey: ["admin", "country-rules", "impact", forced], queryFn: () => ok(client.GET("/api/admin/country-rules/impact", { params: { query: { forced } } })) });
  const customers = useQuery({ queryKey: ["admin", "customers", {}], queryFn: () => ok(client.GET("/api/admin/customers")) });
  return (
    <QueryState query={impact} rows={2}>
      {(rows) => <Effects impacts={rows} names={new Map((customers.data ?? []).map((c) => [c.id, c.name]))} />}
    </QueryState>
  );
}

export function CustomerImpact({ id, forced }: { id: string; forced: boolean }) {
  const impact = useQuery({
    queryKey: ["admin", "customer-country-rules", id, "impact", forced],
    queryFn: () => ok(client.GET("/api/admin/customers/{workspace_id}/country-rules/impact", { params: { path: { workspace_id: id }, query: { forced } } })),
  });
  return (
    <QueryState query={impact} rows={2}>
      {(row) => <Effects impacts={[row]} />}
    </QueryState>
  );
}

/** A question asked inside a dialog, so no second dialog opens on top of it. */
export function Ask({ children, confirmLabel, busy, error, onConfirm, onCancel }: { children: ReactNode; confirmLabel: string; busy: boolean; error: unknown; onConfirm: () => void; onCancel: () => void }) {
  return (
    <div className="space-y-3 rounded-xl border border-line-strong p-3">
      {children}
      <Problem error={error} />
      <div className="flex flex-wrap gap-2">
        <Button size="sm" busy={busy} onClick={onConfirm}>
          {confirmLabel}
        </Button>
        <Button size="sm" variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </div>
  );
}

/** A dialog moves the focus to its first field whenever ``onClose`` changes: keep the first one. */
export const useStable = (onClose: () => void) => useState(() => onClose)[0];
