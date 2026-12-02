/** One customer's country rules: what applies in each country and why, Outbound's rule for this customer, and whether the rules are mandatory for them. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { cx } from "../lib/cx";
import { RULE_TONE, describe, type Effective, type Policy } from "../lib/countryRules";
import { Button, Callout, Dialog, Field, Problem, QueryState, Select } from "../ui/compat";
import { Ask, CustomerImpact, RuleFields, draftOf, ruleBody, useStable } from "./CountryRuleParts";

type Rules = Schemas["WorkspaceRulesOut"];
const SOURCE: Record<string, string> = { workspace: "the customer's own rule", platform: "the rule for every customer", platform_for_workspace: "Outbound's rule for this customer" };

export function CountryRulesDialog({ id, name, onClose }: { id: string; name: string; onClose: () => void }) {
  const close = useStable(onClose);
  const [editing, setEditing] = useState<{ policy: Policy | null; code: string } | null>(null);
  const rules = useQuery({ queryKey: ["admin", "customer-country-rules", id], queryFn: () => ok(client.GET("/api/admin/customers/{workspace_id}/country-rules", { params: { path: { workspace_id: id } } })) });
  return (
    <Dialog
      title={`Country rules · ${name}`}
      onClose={close}
      footer={
        <Button variant="secondary" onClick={close}>
          Done
        </Button>
      }
    >
      {editing ? (
        <EditRule id={id} {...editing} taken={(rules.data?.override ?? []).map((p) => p.country_code)} onClose={() => setEditing(null)} />
      ) : (
        <QueryState query={rules} rows={5}>
          {(r) => (
            <div className="space-y-5">
              <Mandatory key={String(r.forced)} r={r} />
              <section className="space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="font-semibold">By country</h3>
                  <Button size="sm" variant="secondary" onClick={() => setEditing({ policy: null, code: "" })}>
                    <Plus className="size-3.5" aria-hidden /> Add country
                  </Button>
                </div>
                {r.effective.items.length === 0 && <p className="text-small text-muted">No country has a rule, so every lead is held.</p>}
                <ul className="space-y-3">
                  {r.effective.items.map((item) => (
                    <Country key={item.country_code} id={id} item={item} onEdit={() => setEditing({ policy: item.override ?? null, code: item.country_code })} />
                  ))}
                </ul>
              </section>
              <section className="space-y-3">
                <h3 className="font-semibold">What the saved rules do now</h3>
                <CustomerImpact id={id} forced={false} />
                <Release id={id} />
              </section>
            </div>
          )}
        </QueryState>
      )}
    </Dialog>
  );
}

function Mandatory({ r }: { r: Rules }) {
  const queryClient = useQueryClient();
  const saved = r.forced == null ? "follow" : r.forced ? "yes" : "no";
  const [choice, setChoice] = useState<string>(saved);
  const save = useMutation({
    mutationFn: () =>
      ok(client.PUT("/api/admin/customers/{workspace_id}/country-rules/forced", { params: { path: { workspace_id: r.workspace_id } }, body: { forced: choice === "follow" ? null : choice === "yes" } })),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["admin"] }),
  });
  return (
    <section className="space-y-2">
      <Field
        label="Mandatory for this customer"
        hint={
          r.platform_forced
            ? "Country rules are mandatory for every customer, so they are for this one whatever you choose here."
            : "Mandatory: they cannot switch the rules off or skip them for a lead, and the footer is always added."
        }
      >
        <Select value={choice} onChange={(e) => setChoice(e.target.value)}>
          <option value="follow">Follow the platform ({r.platform_forced ? "mandatory" : "not mandatory"})</option>
          <option value="yes">Yes</option>
          <option value="no">No</option>
        </Select>
      </Field>
      {choice !== saved && (
        <Ask
          confirmLabel="Save"
          busy={save.isPending}
          error={save.error}
          onConfirm={() => save.mutate()}
          onCancel={() => {
            save.reset();
            setChoice(saved);
          }}
        >
          {choice === "yes" ? (
            <CustomerImpact id={r.workspace_id} forced />
          ) : (
            <p className="text-small">{r.platform_forced ? "Nothing changes while the rules are mandatory for every customer." : "They may switch the rules off, and skips on single leads count."}</p>
          )}
        </Ask>
      )}
    </section>
  );
}

function Country({ id, item, onEdit }: { id: string; item: Effective; onEdit: () => void }) {
  const queryClient = useQueryClient();
  const [removing, setRemoving] = useState(false);
  const remove = useMutation({
    mutationFn: () => ok(client.DELETE("/api/admin/customers/{workspace_id}/country-rules/{country_code}", { params: { path: { workspace_id: id, country_code: item.country_code } } })),
    onSuccess: () => {
      setRemoving(false);
      void queryClient.invalidateQueries({ queryKey: ["admin"] });
    },
  });
  const parts: [string, Policy | null | undefined][] = [
    ["Every customer", item.platform],
    ["Their own rule", item.own],
    ["This customer", item.override],
  ];
  return (
    <li aria-label={item.country_code} className="rounded-xl border border-line p-3">
      <div className="flex flex-wrap items-baseline gap-x-2">
        <span className="font-mono font-semibold">{item.country_code}</span>
        <span className={cx("font-semibold", RULE_TONE[item.rule])}>{describe(item)}</span>
        <span className="text-label text-muted">from {SOURCE[item.source]}</span>
      </div>
      <dl className="mt-2 grid grid-cols-[7rem_minmax(0,1fr)] gap-x-2 gap-y-1 text-small">
        {parts.map(([label, policy]) => (
          <div key={label} className="contents">
            <dt className="text-muted">{label}</dt>
            <dd>{policy ? describe(policy) : "None"}</dd>
          </div>
        ))}
      </dl>
      {item.problems.length > 0 && (
        <Callout tone="error" className="mt-2">
          {item.problems.join(" ")}
        </Callout>
      )}
      <div className="mt-2 flex flex-wrap gap-2">
        <Button size="sm" variant="secondary" onClick={onEdit}>
          {item.override ? "Edit this customer's rule" : "Set a rule for this customer"}
        </Button>
        {item.override && !removing && (
          <Button size="sm" variant="danger-ghost" onClick={() => setRemoving(true)}>
            Remove it
          </Button>
        )}
      </div>
      {removing && (
        <div className="mt-2">
          <Ask
            confirmLabel="Remove"
            busy={remove.isPending}
            error={remove.error}
            onConfirm={() => remove.mutate()}
            onCancel={() => {
              remove.reset();
              setRemoving(false);
            }}
          >
            <p className="text-small">The customer's own rule and the rule for every customer decide for {item.country_code} again.</p>
          </Ask>
        </div>
      )}
    </li>
  );
}

function EditRule({ id, policy, code, taken, onClose }: { id: string; policy: Policy | null; code: string; taken: string[]; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState(() => draftOf(policy, code));
  const exists = !code && taken.includes(draft.code);
  const save = useMutation({
    mutationFn: () => ok(client.PUT("/api/admin/customers/{workspace_id}/country-rules/{country_code}", { params: { path: { workspace_id: id, country_code: draft.code } }, body: ruleBody(draft) })),
    onSuccess: () => {
      onClose();
      void queryClient.invalidateQueries({ queryKey: ["admin"] });
    },
  });
  return (
    <div className="space-y-3">
      <p className="text-small text-muted">It can only make the rules stricter for this customer. What it does to their leads is shown once it is saved.</p>
      <RuleFields draft={draft} onChange={setDraft} fixed={Boolean(code)} />
      {exists && <Callout tone="attention">This customer already has a rule for {draft.code}: edit it in the list.</Callout>}
      <Problem error={save.error} />
      <div className="flex gap-2">
        <Button busy={save.isPending} disabled={draft.code.length !== 2 || exists} onClick={() => save.mutate()}>
          Save the rule
        </Button>
        <Button variant="secondary" onClick={onClose}>
          Back
        </Button>
      </div>
    </div>
  );
}

function Release({ id }: { id: string }) {
  const queryClient = useQueryClient();
  const release = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/country-rules/release", { params: { path: { workspace_id: id } } })),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["admin"] }),
  });
  return (
    <div className="space-y-2">
      <Button size="sm" variant="secondary" busy={release.isPending} onClick={() => release.mutate()}>
        Release leads this no longer holds
      </Button>
      {release.data && (
        <p role="status" className="text-small text-muted">
          {release.data.leads === 1 ? "1 lead went on." : `${release.data.leads} leads went on.`}
        </p>
      )}
      <Problem error={release.error} />
    </div>
  );
}
