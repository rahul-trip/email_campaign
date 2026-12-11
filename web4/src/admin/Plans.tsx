import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Lock } from "lucide-react";
import { useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { wholeCredits } from "../lib/format";
import { Button, PageHeader } from "../ui/core";
import { Field, Input } from "../ui/form";
import { Notice } from "../ui/Notice";
import {
  Check2,
  Dialog,
  Gate,
  Pill,
  planColour,
  Problem,
  READ_ONLY,
  Saved,
  Section,
} from "./kit";

type Plan = Schemas["PlanDefinition"];
type Catalog = Schemas["PlansOut"];
const FEATURES = [
  "discovery",
  "directory_bypass",
  "follow_ups",
  "auto_send",
] as const;
/** Plain names for the plan features the server knows. */
const FEATURE_NAME: Record<string, string> = {
  discovery: "Automatic searches",
  directory_bypass: "Skip the shared directory",
  follow_ups: "Follow-ups",
  auto_send: "Automatic sending",
};
const featureName = (f: string) => FEATURE_NAME[f] ?? f.replaceAll("_", " ");
const limit = (n: number | null | undefined) =>
  n == null ? "No limit" : n.toLocaleString();

export function PlansPage() {
  const queryClient = useQueryClient();
  const plans = useQuery({
    queryKey: ["admin", "plans"],
    queryFn: () => ok(client.GET("/api/admin/plans")),
  });
  const [editing, setEditing] = useState<Plan | "new" | null>(null);
  const refresh = () =>
    void queryClient.invalidateQueries({ queryKey: ["admin"] });
  const makeDefault = useMutation({
    mutationFn: (v: { plan: string; version: number }) =>
      ok(client.PUT("/api/admin/plans/default", { body: v })),
    onSuccess: refresh,
  });
  const canEdit = plans.data?.can_edit ?? false;
  return (
    <>
      <PageHeader
        title="Plans"
        subtitle="The catalog, in AI credits. A change applies to every customer on the plan, except where a customer has its own override."
        actions={
          plans.data && !canEdit ? (
            <span className="inline-flex min-h-8 items-center gap-1.5 rounded-full border border-line-strong px-3 text-small font-semibold text-ink-2">
              <Lock className="size-3.5" aria-hidden /> Read-only
            </span>
          ) : (
            <Button
              variant="primary"
              disabled={!canEdit}
              title={canEdit ? undefined : READ_ONLY}
              onClick={() => setEditing("new")}
            >
              New plan
            </Button>
          )
        }
      />
      <Problem error={makeDefault.error} className="mb-3" />
      <Gate query={plans} rows={4}>
        {(catalog) => (
          <div className="space-y-4">
            {!catalog.can_edit && (
              <Notice title="Plans are for a superadmin">
                You can read the catalog; ask a superadmin to change a plan or
                the credit rate. You can give a customer extra AI credits on its
                page.
              </Notice>
            )}
            <div className="grid gap-4 lg:grid-cols-3">
              {catalog.plans.map((plan) => (
                <Section
                  key={plan.code}
                  title={<span className="inline-flex items-center gap-2"><span className="size-2.5 rounded-full" style={{ background: planColour(plan.code) }} aria-hidden />{plan.name}</span>}
                  actions={
                    <>
                      {plan.code === catalog.default_plan && (
                        <Pill tone="good">Default for new workspaces</Pill>
                      )}
                      {catalog.can_edit &&
                        plan.code !== catalog.default_plan && (
                          <Button
                            variant="secondary"
                            size="sm"
                            busy={makeDefault.isPending}
                            onClick={() =>
                              makeDefault.mutate({
                                plan: plan.code,
                                version: catalog.version,
                              })
                            }
                          >
                            Make default
                          </Button>
                        )}
                      {catalog.can_edit && (
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => setEditing(plan)}
                        >
                          Edit
                        </Button>
                      )}
                    </>
                  }
                >
                  <dl className="divide-y divide-line text-body">
                    <Row
                      label="AI credits a month"
                      value={limit(plan.monthly_credits)}
                    />
                    <Row label="People" value={limit(plan.seats)} />
                    <Row label="Mailboxes" value={limit(plan.mailboxes)} />
                    <Row
                      label="Active campaigns"
                      value={limit(plan.active_campaigns)}
                    />
                    <Row
                      label="Records per run"
                      value={limit(plan.max_leads_per_run)}
                    />
                    <Row
                      label="Budget per record"
                      value={
                        plan.max_prospect_budget_credits == null
                          ? "No limit"
                          : `${wholeCredits(plan.max_prospect_budget_credits)}`
                      }
                    />
                    <Row
                      label="Days of access"
                      value={
                        plan.access_days
                          ? String(plan.access_days)
                          : "No end date"
                      }
                    />
                    <Row
                      label="Features"
                      value={
                        plan.features.map(featureName).join(", ") || "None"
                      }
                    />
                  </dl>
                  <p className="mt-3 border-t border-line pt-3 text-small text-muted">
                    {plan.customers}{" "}
                    {plan.customers === 1 ? "customer" : "customers"}
                    {plan.code === "free" && " · 500 welcome credits once per new person; refills every month with no end"}
                  </p>
                </Section>
              ))}
            </div>
            <CreditValue catalog={catalog} onDone={refresh} />
          </div>
        )}
      </Gate>
      {editing && plans.data && (
        <EditPlan
          plan={editing === "new" ? null : editing}
          version={plans.data.version}
          customers={editing === "new" ? 0 : editing.customers}
          onClose={() => setEditing(null)}
          onDone={() => {
            setEditing(null);
            refresh();
          }}
        />
      )}
    </>
  );
}

const Row = ({ label, value }: { label: string; value: string }) => (
  <div className="flex justify-between gap-3 py-2">
    <dt className="text-ink-2">{label}</dt>
    <dd className="tnum text-right font-medium">{value}</dd>
  </div>
);

/** What one AI credit stands for: the only place the console shows a conversion to money, for superadmins. */
function CreditValue({
  catalog,
  onDone,
}: {
  catalog: Catalog;
  onDone: () => void;
}) {
  const [cents, setCents] = useState(
    String(catalog.credit_value_micro_usd / 10_000),
  );
  const save = useMutation({
    mutationFn: () =>
      ok(
        client.PUT("/api/admin/plans/credit-value", {
          body: {
            credit_value_micro_usd: Math.max(
              1,
              Math.round(Number(cents) * 10_000),
            ),
            version: catalog.version,
          },
        }),
      ),
    onSuccess: onDone,
  });
  return (
    <Section
      title="What an AI credit stands for"
      subtitle="Customers pay per record, not per call: a record uses 4 when researched and 6 more when reached. This rate only turns what vendors billed for a record into AI credits, to hold it to its budget."
    >
      {!catalog.can_edit ? (
        <p className="text-body font-semibold text-ink">
          One AI credit ={" "}
          {(catalog.credit_value_micro_usd / 10_000).toLocaleString(undefined, {
            maximumFractionDigits: 4,
          })}{" "}
          US cent of vendor cost
        </p>
      ) : (
        <div className="flex flex-wrap items-end gap-3">
          <Field label="One AI credit equals this much vendor cost, in US cents">
            {(p) => (
              <Input
                {...p}
                type="number"
                min={0.0001}
                step="0.1"
                value={cents}
                disabled={!catalog.can_edit}
                onChange={(e) => setCents(e.target.value)}
                className="w-32"
              />
            )}
          </Field>
          {catalog.can_edit && (
            <Button
              variant="secondary"
              busy={save.isPending}
              disabled={!(Number(cents) > 0)}
              onClick={() => save.mutate()}
            >
              Save rate
            </Button>
          )}
          <Saved show={save.isSuccess}>Saved.</Saved>
        </div>
      )}
      <Problem error={save.error} className="mt-3" />
    </Section>
  );
}

const num = (text: string): number | null =>
  text.trim() === "" ? null : Math.max(0, Math.round(Number(text)));
const text = (n: number | null | undefined, fallback = "") =>
  n == null ? fallback : String(n);

function EditPlan({
  plan,
  version,
  customers,
  onClose,
  onDone,
}: {
  plan: Plan | null;
  version: number;
  customers: number;
  onClose: () => void;
  onDone: () => void;
}) {
  const [code, setCode] = useState(plan?.code ?? "");
  const [name, setName] = useState(plan?.name ?? "");
  const [monthly, setMonthly] = useState(
    text(plan ? plan.monthly_credits : 100),
  );
  const [budget, setBudget] = useState(
    text(plan ? plan.max_prospect_budget_credits : 50),
  );
  const [seats, setSeats] = useState(text(plan?.seats));
  const [mailboxes, setMailboxes] = useState(text(plan?.mailboxes));
  const [campaigns, setCampaigns] = useState(text(plan?.active_campaigns));
  const [days, setDays] = useState(text(plan?.access_days));
  const [features, setFeatures] = useState<string[]>(
    plan?.features ?? ["discovery"],
  );
  const save = useMutation({
    mutationFn: () =>
      ok(
        client.PUT("/api/admin/plans/{code}", {
          params: { path: { code: code.trim() } },
          body: {
            name: name.trim(),
            monthly_credits: num(monthly),
            seats: num(seats),
            mailboxes: num(mailboxes),
            active_campaigns: num(campaigns),
            max_prospect_budget_credits: num(budget),
            max_leads_per_run: plan?.max_leads_per_run ?? null,
            features,
            access_days: num(days),
            version,
          },
        }),
      ),
    onSuccess: onDone,
  });
  const number = (
    label: string,
    value: string,
    set: (v: string) => void,
    hint?: string,
  ) => (
    <Field label={label} hint={hint}>
      {(p) => (
        <Input
          {...p}
          type="number"
          min={0}
          value={value}
          onChange={(e) => set(e.target.value)}
          placeholder="No limit"
        />
      )}
    </Field>
  );
  return (
    <Dialog
      title={plan ? `Edit ${plan.name}` : "New plan"}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            busy={save.isPending}
            disabled={!code.trim() || !name.trim()}
            onClick={() => save.mutate()}
          >
            {plan && customers
              ? `Save · applies to ${customers} ${customers === 1 ? "customer" : "customers"}`
              : "Save"}
          </Button>
        </>
      }
    >
      <div className="grid grid-cols-2 gap-3">
        <Field label="Code" hint={plan ? "Fixed." : "Letters, digits, - and _"}>
          {(p) => (
            <Input
              {...p}
              value={code}
              disabled={Boolean(plan)}
              onChange={(e) => setCode(e.target.value)}
            />
          )}
        </Field>
        <Field label="Name">
          {(p) => (
            <Input
              {...p}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          )}
        </Field>
      </div>
      <p className="text-small text-muted">
        Leave a number empty for no limit.
      </p>
      <div className="grid grid-cols-2 gap-3">
        {number(
          "AI credits a month",
          monthly,
          setMonthly,
          "A record uses 4 when researched, 6 more when reached.",
        )}
        {number(
          "Budget per record, at most",
          budget,
          setBudget,
          "The most a customer may set.",
        )}
      </div>
      <div className="grid grid-cols-3 gap-3">
        {number("People", seats, setSeats)}
        {number("Mailboxes", mailboxes, setMailboxes)}
        {number("Active campaigns", campaigns, setCampaigns)}
      </div>
      {number(
        "Days of access for a new customer",
        days,
        setDays,
        "Empty: no end date.",
      )}
      <fieldset className="space-y-1">
        <legend className="mb-1 text-small font-semibold text-ink-2">
          Features
        </legend>
        {FEATURES.map((f) => (
          <Check2
            key={f}
            label={featureName(f)}
            checked={features.includes(f)}
            onChange={(on) =>
              setFeatures(
                on ? [...features, f] : features.filter((x) => x !== f),
              )
            }
          />
        ))}
      </fieldset>
      <Problem error={save.error} />
    </Dialog>
  );
}
