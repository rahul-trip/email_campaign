import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, Plus, Search, X } from "lucide-react";
import { useEffect, useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { ago, credits, usd } from "../lib/format";
import { AccessPill } from "./Customer";
import { Button, Empty, PageHeader } from "../ui/core";
import { ChipToggle, Field, Input, Select } from "../ui/form";
import { cx } from "../lib/cx";
import { Dialog, Gate, KindBadge, KindOptions, Pill, PlanBadge, Problem, SortTh, Table, Td, Th, healthOf, useSort, type Kind } from "./kit";
import { A, useGo, useParam } from "./nav";
import { poll } from "../lib/poll";

type Row = Schemas["CustomerRowOut"];

// ------------------------------------------------------------------ groups by access, most urgent first

type GroupKey = "ended" | "ending" | "held" | "open" | "deleting" | "deleted";
const DAY = 86_400_000;
const daysLeft = (r: Row) => (r.access_until ? (new Date(r.access_until).getTime() - Date.now()) / DAY : Infinity);
const time = (iso?: string | null) => (iso ? new Date(iso).getTime() : 0);
const troubled = (r: Row) => !["good", "muted"].includes(healthOf(r).tone);
const byName = (a: Row, b: Row) => a.name.localeCompare(b.name);

/** The groups in the order staff should look at them; each has its own useful default order. */
const GROUPS: { key: GroupKey; title: string; hint: string; tone: "error" | "attention" | "good" | "muted"; order: (a: Row, b: Row) => number; folded?: boolean }[] = [
  { key: "ended", title: "Access ended", hint: "Read-only until you extend their access. Most recently ended first.", tone: "error", order: (a, b) => time(b.access_until) - time(a.access_until) },
  { key: "ending", title: "Ending within 7 days", hint: "Extend now or they go read-only. Soonest first.", tone: "attention", order: (a, b) => daysLeft(a) - daysLeft(b) },
  { key: "held", title: "Suspended or paused", hint: "Stopped by staff. Restore them on their page.", tone: "attention", order: byName },
  { key: "open", title: "Open", hint: "Working normally. Those with a problem first.", tone: "good", order: (a, b) => Number(troubled(b)) - Number(troubled(a)) || byName(a, b) },
  { key: "deleting", title: "Waiting to be deleted", hint: "Closed; can be restored until the date. Soonest first.", tone: "muted", order: (a, b) => time(a.deletion_due_at) - time(b.deletion_due_at) },
  { key: "deleted", title: "Deleted", hint: "Kept for the books only.", tone: "muted", order: byName, folded: true },
];

function groupOf(r: Row): GroupKey {
  if (r.status === "deleted") return "deleted";
  if (r.status === "pending_deletion") return "deleting";
  if (r.status === "suspended" || r.status === "paused" || r.access === "locked") return "held";
  if (r.access === "read_only") return "ended";
  return daysLeft(r) <= 7 ? "ending" : "open";
}

// ------------------------------------------------------------------ quick filters

const QUIET_DAYS = 14;
/** One click each, combined with "and"; each shows how many it would leave. */
const QUICK: { key: string; label: string; test: (r: Row) => boolean }[] = [
  { key: "attention", label: "Needs attention", test: (r) => ["ended", "ending"].includes(groupOf(r)) || r.open_request || r.waiting > 0 || r.mailbox_problems > 0 || r.near_limit },
  { key: "asked", label: "Asked for credits", test: (r) => r.open_request },
  { key: "waiting", label: "Waiting for credits", test: (r) => r.waiting > 0 },
  { key: "near", label: "Near a limit", test: (r) => r.near_limit },
  { key: "mailbox", label: "Mailbox problem", test: (r) => r.mailbox_problems > 0 },
  { key: "quiet", label: `Quiet ${QUIET_DAYS}+ days`, test: (r) => !["deleted", "deleting"].includes(groupOf(r)) && Date.now() - time(r.last_active) > QUIET_DAYS * DAY },
];

const words = (r: Row) => `${r.name} ${r.slug} ${r.plan_name}`.toLowerCase();

export function CustomersPage() {
  const go = useGo();
  const [q, setQ] = useParam("q");
  const [text, setText] = useState(q);
  const [plan, setPlan] = useParam("plan");
  const [kind, setKind] = useParam("kind");
  const [show, setShow] = useParam("show"); // quick filters, comma separated
  const [inviting, setInviting] = useState(false);
  const [opened, setOpened] = useState<Partial<Record<GroupKey, boolean>>>({});
  const sorter = useSort<Row>({ name: (r) => r.name.toLowerCase(), kind: (r) => r.kind, plan: (r) => r.plan_name, used: (r) => r.credits.used_milli, month: (r) => r.credits_milli, active: (r) => time(r.last_active), health: (r) => healthOf(r).word });
  const rows = useQuery({ queryKey: ["admin", "customers", "all"], queryFn: () => ok(client.GET("/api/admin/customers", { params: { query: {} } })), ...poll.lists });
  const plans = useQuery({ queryKey: ["admin", "plans"], queryFn: () => ok(client.GET("/api/admin/plans")) });

  // The search answers as you type; the address follows a moment later so a link keeps it.
  useEffect(() => setText(q), [q]);
  useEffect(() => {
    if (text === q) return;
    const t = window.setTimeout(() => setQ(text), 300);
    return () => window.clearTimeout(t);
  }, [text]); // eslint-disable-line react-hooks/exhaustive-deps
  // "/" jumps to the search from anywhere on the page.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLElement && (e.target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName));
      if (e.key === "/" && !typing && !e.metaKey && !e.ctrlKey) {
        e.preventDefault();
        document.querySelector<HTMLInputElement>("input[data-customer-search]")?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const picked = show ? show.split(",").filter((k) => QUICK.some((f) => f.key === k)) : [];
  const toggle = (key: string) => setShow((picked.includes(key) ? picked.filter((k) => k !== key) : [...picked, key]).join(","));
  const needle = text.trim().toLowerCase();
  const base = (rows.data ?? []).filter((r) => (!needle || words(r).includes(needle)) && (!plan || r.plan_code === plan) && (!kind || r.kind === kind));
  const passes = (r: Row, keys: string[]) => keys.every((k) => QUICK.find((f) => f.key === k)!.test(r));
  const shown = base.filter((r) => passes(r, picked));
  const filtered = Boolean(needle || plan || kind || picked.length);
  const clear = () => {
    setText("");
    [setQ, setPlan, setKind, setShow].forEach((set) => set(""));
  };
  const total = rows.data?.length ?? 0;
  return (
    <>
      <PageHeader
        title="Customers"
        subtitle="Grouped by access, the most urgent first. Open one to change its plan, credits or access."
        actions={
          <Button variant="primary" onClick={() => setInviting(true)}>
            <Plus className="size-4" aria-hidden /> Invite customer
          </Button>
        }
      />
      <div className="card mb-4 space-y-3 p-3">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Search" className="min-w-56 flex-1">
            {(p) => (
              <div className="relative">
                <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" aria-hidden />
                <Input
                  {...p}
                  data-customer-search
                  type="search"
                  value={text}
                  placeholder="Name, short name or plan; Enter opens the only match"
                  title="Press / to search from anywhere on the page"
                  className="pr-9 pl-9"
                  onChange={(e) => setText(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Escape") setText("");
                    if (e.key === "Enter" && shown.length === 1) void go({ to: "/customers/$id", params: { id: shown[0]!.id } });
                  }}
                />
                <kbd aria-hidden className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 rounded border border-line bg-surface-2 px-1.5 font-mono text-label text-muted">/</kbd>
              </div>
            )}
          </Field>
          <Field label="Plan">
            {(p) => (
              <Select {...p} value={plan} onChange={(e) => setPlan(e.target.value)}>
                <option value="">Every plan</option>
                {plans.data?.plans.map((pl) => (
                  <option key={pl.code} value={pl.code}>
                    {pl.name}
                  </option>
                ))}
                <option value="unlimited">Unlimited</option>
              </Select>
            )}
          </Field>
          <Field label="Kind">
            {(p) => (
              <Select {...p} value={kind} onChange={(e) => setKind(e.target.value)}>
                <option value="">Both kinds</option>
                <KindOptions />
              </Select>
            )}
          </Field>
        </div>
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Show only">
          <span className="text-small text-muted">Show only</span>
          {QUICK.map((f) => {
            const on = picked.includes(f.key);
            const count = base.filter((r) => passes(r, on ? picked : [...picked, f.key])).length;
            return (
              <ChipToggle key={f.key} picked={on} disabled={!on && count === 0} onToggle={() => toggle(f.key)}>
                {f.label} <span className="tnum text-muted">{count}</span>
              </ChipToggle>
            );
          })}
          <span role="status" className="ml-auto text-small text-muted">
            {rows.data && (filtered ? `${shown.length} of ${total}` : `${total} ${total === 1 ? "customer" : "customers"}`)}
          </span>
          {filtered && (
            <Button variant="tertiary" size="sm" onClick={clear}>
              <X className="size-4" aria-hidden /> Clear all
            </Button>
          )}
        </div>
      </div>
      <Gate query={rows} rows={6}>
        {() =>
          shown.length === 0 ? (
            <Empty title={filtered ? "No customer matches" : "No customers yet"} action={filtered ? <Button variant="secondary" onClick={clear}>Clear all</Button> : <Button variant="primary" onClick={() => setInviting(true)}>Invite the first one</Button>}>
              {filtered ? "Change or clear the search and filters." : "No customer has been invited yet."}
            </Empty>
          ) : (
            <Table>
              <thead>
                <tr>
                  <SortTh id="name" label="Customer" s={sorter} />
                  <SortTh id="kind" label="Kind" s={sorter} />
                  <SortTh id="plan" label="Plan" s={sorter} />
                  <Th>Access</Th>
                  <SortTh id="used" label="AI credits used" s={sorter} className="text-right" />
                  <SortTh id="month" label="Used this month" s={sorter} className="text-right" />
                  <Th>Skips directory</Th>
                  <SortTh id="active" label="Last activity" s={sorter} />
                  <SortTh id="health" label="Health" s={sorter} />
                </tr>
              </thead>
              {GROUPS.map((g) => {
                const members = shown.filter((r) => groupOf(r) === g.key);
                if (members.length === 0) return null;
                // A search or filter opens a folded group: what was asked for is never hidden.
                const open = opened[g.key] ?? (!g.folded || filtered);
                const ordered = sorter.sort ? sorter.apply(members) : [...members].sort(g.order);
                return (
                  <tbody key={g.key} aria-label={g.title}>
                    <tr className="bg-surface-2">
                      <th scope="rowgroup" colSpan={9} className="border-b border-line px-3 py-2 text-left font-normal">
                        <button type="button" aria-expanded={open} onClick={() => setOpened({ ...opened, [g.key]: !open })} className="flex w-full flex-wrap items-center gap-x-2 gap-y-0.5 rounded-lg text-left">
                          <ChevronDown className={cx("size-4 shrink-0 text-muted transition-transform duration-150", !open && "-rotate-90")} aria-hidden />
                          <Pill tone={g.tone}>{g.title}</Pill>
                          <span className="tnum text-small font-semibold text-ink">{members.length}</span>
                          <span className="text-small text-muted">{g.hint}</span>
                        </button>
                      </th>
                    </tr>
                    {open && ordered.map((row) => <CustomerLine key={row.id} row={row} />)}
                  </tbody>
                );
              })}
            </Table>
          )
        }
      </Gate>
      {inviting && <InviteDialog onClose={() => setInviting(false)} />}
    </>
  );
}

function CustomerLine({ row }: { row: Row }) {
  const health = healthOf(row);
  return (
    <tr className="hover:bg-surface-2">
      <Td label="Customer">
        <A to="/customers/$id" params={{ id: row.id }} className="font-semibold text-ink hover:text-primary hover:underline">
          {row.name}
        </A>
        <span className="block font-mono text-label text-muted">{row.slug}</span>
      </Td>
      <Td label="Kind">
        <KindBadge kind={row.kind} />
      </Td>
      <Td label="Plan"><PlanBadge code={row.plan_code} name={row.plan_name} /></Td>
      <Td label="Access">
        <AccessPill row={row} />
      </Td>
      <Td label="AI credits used" className="tnum text-right">
        {credits(row.credits.used_milli, false)} / {row.credits.allowance == null ? "No limit" : row.credits.allowance}
        {row.credits.allowance ? <span className="mt-1 block h-1.5 overflow-hidden rounded-full bg-surface-3"><span className={row.credits.used_milli >= row.credits.allowance * 1000 ? "block h-full bg-error" : row.credits.used_milli >= row.credits.allowance * 800 ? "block h-full bg-attention" : "block h-full bg-primary"} style={{ width: `${Math.min(100, row.credits.used_milli / row.credits.allowance / 10)}%` }} /></span> : null}
        {row.waiting > 0 && <span className="ml-2 inline-block"><Pill tone="attention">{row.waiting} waiting</Pill></span>}
      </Td>
      <Td label="Used this month" className="tnum text-right">
        {credits(row.credits_milli, false)}
        <span className="block text-label text-muted">{usd(row.cost_micro_usd)} cost</span>
      </Td>
      <Td label="Skips directory" className="text-muted">{row.features.includes("directory_bypass") ? "Allowed" : "Off"}</Td>
      <Td label="Last activity" className="text-muted">{row.last_active ? ago(row.last_active) : "Never"}</Td>
      <Td label="Health">
        <Pill tone={health.tone}>{health.word}</Pill>
      </Td>
    </tr>
  );
}

function InviteDialog({ onClose }: { onClose: () => void }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [website, setWebsite] = useState("");
  const [email, setEmail] = useState("");
  const [kind, setKind] = useState<Kind>("seller");
  const seeker = kind === "job_seeker";
  const invite = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers", { body: { name: name.trim(), website: seeker ? "" : website.trim(), admin_email: email.trim(), kind } })),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["admin"] }),
  });
  return (
    <Dialog
      title="Invite a customer"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {invite.isSuccess ? "Close" : "Cancel"}
          </Button>
          {!invite.isSuccess && (
            <Button variant="primary" busy={invite.isPending} disabled={!name.trim() || !email.includes("@")} onClick={() => invite.mutate()}>
              Create and invite
            </Button>
          )}
        </>
      }
    >
      {invite.isSuccess ? (
        <p role="status" className="text-body">
          Created. {invite.data.invited} has an invitation by email; they set a password and start the guided setup. The new workspace is on the default plan.
        </p>
      ) : (
        <>
          <Field label="Kind" hint="What they will use Outbound for. It cannot be changed later.">
            {(p) => (
              <Select {...p} value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
                <KindOptions />
              </Select>
            )}
          </Field>
          <Field label={seeker ? "Their name" : "Company name"}>{(p) => <Input {...p} value={name} onChange={(e) => setName(e.target.value)} autoFocus />}</Field>
          {!seeker && <Field label="Website" hint="Optional. Fills in their profile.">{(p) => <Input {...p} value={website} onChange={(e) => setWebsite(e.target.value)} placeholder="company.example" />}</Field>}
          <Field label={seeker ? "Their email" : "First admin's email"}>{(p) => <Input {...p} type="email" value={email} onChange={(e) => setEmail(e.target.value)} />}</Field>
          <Problem error={invite.error} />
        </>
      )}
    </Dialog>
  );
}
