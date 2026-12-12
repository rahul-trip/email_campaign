/**
 * One customer. Credits appear once (the AI credits card on Overview); the account is suspended or
 * restored from one place (Access); every delete, removal, role change and restore asks the same
 * ConfirmDialog; a note goes into the audit log. Staff see the platform cost too, labelled apart.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { useState, type ReactNode } from "react";
import { ApiProblem, client, ok, type Schemas } from "../api/client";
import { ago, credits, usd, wholeCredits } from "../lib/format";
import { Button, PageHeader } from "../ui/core";
import { Field, Input, Segmented, Select, Textarea } from "../ui/form";
import { Tabs } from "../ui/nav";
import { Notice } from "../ui/Notice";
import { ConfirmDialog } from "../ui/overlay";
import { Check2, Dialog, Gate, KindBadge, NoteField, Pill, PlanBadge, Problem, READ_ONLY, Section, Stat, Table, Td, Th, When, useStaff, type Kind } from "./kit";
import { A, useParam, useRouteId } from "./nav";
import { SEEKER_MESSAGES, SELLER_MESSAGES, firstName, message, type Stage } from "./whatsapp";
import { DirectorySync } from "./DirectorySync";
import { CustomerRequests } from "./board/CustomerRequests";
import { ReportDownload } from "../ui/ReportDownload";

type Detail = Schemas["CustomerDetailOut"];
type Row = Schemas["CustomerRowOut"];
const TABS = ["overview", "requests", "plan", "people", "mailboxes", "activity"] as const;
type Tab = (typeof TABS)[number];

const say = <T,>(kind: Kind | undefined, seller: T, seeker: T): T => (kind === "job_seeker" ? seeker : seller);
const day = (iso: string) => new Date(iso).toLocaleDateString();
const STEP = { discovery: "Finding companies", research: "Research", contacts: "Finding the person", copy: "Writing" } as Record<string, string>;
const stepName = (step: string) => STEP[step] ?? step.replaceAll("_", " ");

/** The access state in words: suspended, ended, until a date. */
export function AccessPill({ row }: { row: Pick<Row, "access" | "access_until" | "status" | "engine_stop"> }) {
  if (row.status === "suspended") return <Pill tone="error">Suspended</Pill>;
  if (row.status === "paused") return <Pill tone="attention">Runs paused</Pill>;
  if (row.status === "pending_deletion") return <Pill tone="error">Waiting to be deleted</Pill>;
  if (row.status === "deleted") return <Pill tone="muted">Deleted</Pill>;
  if (row.access === "read_only") return <Pill tone="error">Ended {row.access_until ? day(row.access_until) : ""}</Pill>;
  if (!row.access_until) return <Pill tone="good">No end date</Pill>;
  const days = Math.ceil((new Date(row.access_until).getTime() - Date.now()) / 86_400_000);
  return <Pill tone={days <= 7 ? "attention" : "good"}>Until {new Date(row.access_until).toLocaleDateString(undefined, { day: "numeric", month: "short" })}</Pill>;
}

export function CustomerPage() {
  const id = useRouteId();
  const [tab, setTab] = useParam("tab", "overview");
  const queryClient = useQueryClient();
  const detail = useQuery({ queryKey: ["admin", "customer", id], queryFn: () => ok(client.GET("/api/admin/customers/{workspace_id}", { params: { path: { workspace_id: id } } })) });
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["admin"] });
  // Old links said ?tab=access: its controls are on the overview now.
  const current = (TABS as readonly string[]).includes(tab) ? (tab as Tab) : "overview";
  return (
    <>
      <A to="/customers" className="mb-2 inline-flex min-h-8 items-center gap-1 text-small font-semibold text-muted hover:text-ink">
        <ArrowLeft className="size-4" aria-hidden /> Customers
      </A>
      <Gate query={detail} rows={6}>
        {(d) => (
          <>
            <Header d={d} onChange={refresh} />
            <Banners d={d} onChange={refresh} />
            <Tabs
              label="Customer"
              value={current}
              onChange={setTab}
              tabs={[
                { value: "overview", label: "Overview" },
                { value: "requests", label: "Requests and messages" },
                { value: "plan", label: "Plan and limits" },
                { value: "people", label: "People", count: d.members.length },
                { value: "mailboxes", label: "Mailboxes", count: d.mailboxes.length },
                { value: "activity", label: "Activity" },
              ]}
            />
            <div role="tabpanel" className="mt-4">
              {current === "overview" && <Overview d={d} onChange={refresh} />}
              {current === "requests" && <CustomerRequests workspaceId={d.row.id} />}
              {current === "plan" && <PlanAndLimits d={d} onChange={refresh} />}
              {current === "people" && (
                <>
                  <People d={d} onChange={refresh} />
                  <SignInHelp workspaceId={d.row.id} />
                </>
              )}
              {current === "mailboxes" && <Mailboxes d={d} onChange={refresh} />}
              {current === "activity" && <Activity d={d} />}
            </div>
          </>
        )}
      </Gate>
    </>
  );
}

// ------------------------------------------------------------------ header

function Header({ d, onChange }: { d: Detail; onChange: () => void }) {
  const { isSuper } = useStaff();
  const [granting, setGranting] = useState(false);
  const row = d.row;
  const gone = row.status === "deleted" || row.status === "pending_deletion";
  const done = () => {
    setGranting(false);
    onChange();
  };
  return (
    <>
      <PageHeader
        title={
          <span className="flex flex-wrap items-center gap-2">
            {row.name}
            <span className="font-mono text-small font-normal text-muted">{row.slug}</span>
          </span>
        }
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <KindBadge kind={row.kind} />
            <PlanBadge code={row.plan_code} name={row.plan_name} />
            <AccessPill row={row} />
            {row.country_rules && <Pill tone="muted">Country rules {row.country_rules}</Pill>}
            {row.engine_stop && <Pill tone="attention">{row.engine_stop === "platform" ? "Automatic work stopped by staff" : "Automatic work stopped by the customer"}</Pill>}
            <span>
              {row.members} {row.members === 1 ? "member" : "members"} · {row.mailboxes} {row.mailboxes === 1 ? "mailbox" : "mailboxes"}
            </span>
          </span>
        }
        actions={
          <>
            <Button variant="primary" disabled={gone} onClick={() => setGranting(true)}>
              Grant AI credits
            </Button>
            {isSuper ? (
              <a href={`/w/${row.slug}/`} className="inline-flex min-h-10 items-center gap-1.5 rounded-control border border-line-strong bg-surface px-4 text-body font-semibold text-ink hover:bg-surface-2">
                Open workspace <ExternalLink className="size-4" aria-hidden />
              </a>
            ) : (
              <Button variant="secondary" disabled title={READ_ONLY}>
                Open workspace
              </Button>
            )}
          </>
        }
      />
      {granting && <GrantDialog d={d} onClose={() => setGranting(false)} onDone={done} />}
    </>
  );
}

function Banners({ d, onChange }: { d: Detail; onChange: () => void }) {
  const row = d.row;
  const [dismissing, setDismissing] = useState(false);
  const [restoring, setRestoring] = useState(false);
  const restore = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/restore", { params: { path: { workspace_id: row.id } } })),
    onSuccess: () => {
      setRestoring(false);
      onChange();
    },
  });
  const dismiss = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/dismiss-request", { params: { path: { workspace_id: row.id } } })),
    onSuccess: () => {
      setDismissing(false);
      onChange();
    },
  });
  const latest = d.requests[0];
  return (
    <div className="mb-4 space-y-3 empty:hidden">
      {row.status === "pending_deletion" && (
        <Notice tone="error" title="Waiting to be deleted" action={<Button variant="secondary" size="sm" onClick={() => setRestoring(true)}>Restore the customer</Button>}>
          Closed to its members. Everything is deleted on {row.deletion_due_at ? day(row.deletion_due_at) : "the due date"}; until then you can restore it.
        </Notice>
      )}
      {row.status === "deleted" && (
        <Notice tone="error" title="Deleted">
          {say(row.kind, "Its leads, mailboxes and settings are gone.", "Their profile, sources, companies, public pages, mailboxes and settings are gone.")} Its plan, credits, costs and history are kept for the books.
        </Notice>
      )}
      {latest && row.open_request && (
        <Notice tone="warn" title="They asked for more AI credits" action={<Button variant="secondary" size="sm" onClick={() => setDismissing(true)}>Dismiss without granting</Button>}>
          {latest.data.amount ? wholeCredits(Number(latest.data.amount)) : latest.data.step ? stepName(String(latest.data.step)) : "No amount named"}
          {latest.note ? `: “${latest.note}”` : ""} · <When iso={latest.at} time />
        </Notice>
      )}
      <ConfirmDialog open={restoring} title={`Restore ${row.name}?`} confirmLabel="Restore the customer" busy={restore.isPending} onCancel={() => setRestoring(false)} onConfirm={() => restore.mutate()}>
        It opens to its members again at once, with everything it had.
        <Problem error={restore.error} className="mt-2" />
      </ConfirmDialog>
      <ConfirmDialog open={dismissing} title="Dismiss the request?" confirmLabel="Dismiss" busy={dismiss.isPending} onCancel={() => setDismissing(false)} onConfirm={() => dismiss.mutate()}>
        Nothing is granted. They can ask again.
        <Problem error={dismiss.error} className="mt-2" />
      </ConfirmDialog>
    </div>
  );
}

// ------------------------------------------------------------------ dialogs

function GrantDialog({ d, onClose, onDone }: { d: Detail; onClose: () => void; onDone: () => void }) {
  const [amount, setAmount] = useState(500);
  const [expiry, setExpiry] = useState<"period" | "date" | "never">("period");
  const [date, setDate] = useState("");
  const [note, setNote] = useState("");
  const [resume, setResume] = useState(true);
  const waiting = d.row.waiting;
  const remaining = d.row.credits.remaining_milli;
  const expires = expiry === "period" ? d.row.period_end : expiry === "date" && date ? new Date(`${date}T23:59:59`).toISOString() : null;
  const grant = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/grants", { params: { path: { workspace_id: d.row.id } }, body: { amount, expires_at: expires, note, resume_now: resume } })),
  });
  return (
    <Dialog
      title={`Grant AI credits · ${d.row.name}`}
      onClose={grant.isSuccess ? onDone : onClose}
      footer={
        grant.isSuccess ? (
          <Button variant="primary" onClick={onDone}>Done</Button>
        ) : (
          <>
            <Button variant="secondary" onClick={onClose}>Cancel</Button>
            <Button variant="primary" busy={grant.isPending} disabled={amount < 1 || (expiry === "date" && !date)} onClick={() => grant.mutate()}>
              Grant {wholeCredits(amount)}
            </Button>
          </>
        )
      }
    >
      {grant.isSuccess ? (
        <p role="status" className="text-body">
          Granted {wholeCredits(amount)}.{" "}
          {grant.data.resumed_leads + grant.data.resumed_rows > 0 ? `${grant.data.resumed_rows} waiting added and ${grant.data.resumed_leads} set going.` : "Nothing was waiting."}
        </p>
      ) : (
        <>
          <Field label="AI credits" hint="Added to each month's allowance while the grant lasts.">{(p) => <Input {...p} type="number" min={1} step="100" value={amount} onChange={(e) => setAmount(Math.max(0, Math.round(Number(e.target.value))))} className="w-40" />}</Field>
          <Field label="Expires">
            {() => (
              <Segmented
                label="Expires"
                value={expiry}
                onChange={setExpiry}
                options={[
                  { value: "period", label: `End of period (${day(d.row.period_end)})` },
                  { value: "date", label: "On a date" },
                  { value: "never", label: "Never" },
                ]}
              />
            )}
          </Field>
          {expiry === "date" && <Field label="Expiry date">{(p) => <Input {...p} type="date" value={date} onChange={(e) => setDate(e.target.value)} className="w-44" />}</Field>}
          <NoteField value={note} onChange={setNote} />
          <Check2 label={`Set waiting work going now${waiting ? ` (${waiting} waiting)` : ""}`} checked={resume} onChange={setResume} />
          {remaining !== null && <p className="text-small text-muted">Left after: {credits(remaining + amount * 1000)} this month.</p>}
          <Problem error={grant.error} />
        </>
      )}
    </Dialog>
  );
}

function ExtendDialog({ d, onClose, onDone }: { d: Detail; onClose: () => void; onDone: () => void }) {
  const [days, setDays] = useState<number | "date">(30);
  const [date, setDate] = useState("");
  const [note, setNote] = useState("");
  const base = Math.max(Date.now(), d.row.access_until ? new Date(d.row.access_until).getTime() : Date.now());
  const preview = days === "date" ? (date ? new Date(`${date}T23:59:59`) : null) : new Date(base + days * 86_400_000);
  const extend = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/access", { params: { path: { workspace_id: d.row.id } }, body: days === "date" ? { until: preview?.toISOString(), note } : { days, note } })),
    onSuccess: onDone,
  });
  return (
    <Dialog
      title={`Extend access · ${d.row.name}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="primary" busy={extend.isPending} disabled={!preview} onClick={() => extend.mutate()}>Extend</Button>
        </>
      }
    >
      {d.row.access === "read_only" && <Notice tone="warn" title="Access has ended">The workspace is read-only. Extending reopens it at once and the worker continues where it stopped.</Notice>}
      <Field label="Add">
        {(p) => (
          <Select {...p} value={String(days)} onChange={(e) => setDays(e.target.value === "date" ? "date" : Number(e.target.value))}>
            <option value="7">7 days</option>
            <option value="14">14 days</option>
            <option value="30">30 days</option>
            <option value="90">90 days</option>
            <option value="date">Until a date…</option>
          </Select>
        )}
      </Field>
      {days === "date" && <Field label="Until">{(p) => <Input {...p} type="date" value={date} onChange={(e) => setDate(e.target.value)} />}</Field>}
      {preview && (
        <p className="text-body">
          New end: <strong>{preview.toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" })}</strong>
        </p>
      )}
      <NoteField value={note} onChange={setNote} />
      <Problem error={extend.error} />
    </Dialog>
  );
}

// ------------------------------------------------------------------ overview

/** Everything staff change for this customer, on the first tab: the controls with their state, credits, then the record. */
function Overview({ d, onChange }: { d: Detail; onChange: () => void }) {
  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-2">
        <Controls d={d} onChange={onChange} />
        <CreditsCard d={d} onChange={onChange} />
      </div>
      <GettingStarted d={d} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Section title="Totals" subtitle="Staff only: the platform cost is what vendors billed us, not what the customer pays.">
          <dl className="space-y-2 text-body">
            <Line label={say(d.row.kind, "Leads", "Companies")} value={d.row.leads} />
            <Line label="Platform cost this month" value={usd(d.row.cost_micro_usd)} />
            <Line label="Last active" value={d.row.last_active ? new Date(d.row.last_active).toLocaleString() : "Never"} />
            <Line label="On this plan since" value={d.plan_started_at ? day(d.plan_started_at) : "Not known"} />
          </dl>
        </Section>
        <DirectorySync workspaceId={d.row.id} disabled={d.row.status === "deleted"} />
      </div>
      <DangerZone d={d} onChange={onChange} />
    </div>
  );
}

const Line = ({ label, value }: { label: string; value: ReactNode }) => (
  <div className="flex justify-between gap-3">
    <dt className="text-muted">{label}</dt>
    <dd className="tnum font-medium">{value}</dd>
  </div>
);

/** The one place this customer's AI credits are shown: the meter, the override, waiting work and every grant. */
function CreditsCard({ d, onChange }: { d: Detail; onChange: () => void }) {
  const c = d.row.credits;
  const [editing, setEditing] = useState(false);
  const [revoking, setRevoking] = useState<{ kind: "grant" | "override"; id: string; label: string } | null>(null);
  const revoke = useMutation({
    mutationFn: (v: { kind: "grant" | "override"; id: string }) =>
      v.kind === "grant"
        ? ok(client.DELETE("/api/admin/customers/{workspace_id}/grants/{grant_id}", { params: { path: { workspace_id: d.row.id, grant_id: v.id } } }))
        : ok(client.DELETE("/api/admin/customers/{workspace_id}/overrides/{override_id}", { params: { path: { workspace_id: d.row.id, override_id: v.id } } })),
    onSuccess: () => {
      setRevoking(null);
      onChange();
    },
  });
  const resume = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/resume", { params: { path: { workspace_id: d.row.id } } })),
    onSuccess: onChange,
  });
  const used = Math.round(c.used_milli / 1000);
  const share = c.allowance === null ? 0 : c.allowance === 0 ? 1 : Math.min(1, used / c.allowance);
  const history = [
    ...d.grants.map((g) => ({ at: g.created_at, id: g.id, kind: "grant" as const, dead: g.revoked_at, text: `+${wholeCredits(g.amount)}`, extra: g.expires_at ? `expires ${day(g.expires_at)}` : "never expires", note: g.note })),
    ...d.overrides
      .filter((o) => o.key === "monthly_credits")
      .map((o) => ({ at: o.created_at, id: o.id, kind: "override" as const, dead: o.revoked_at, text: `Monthly set to ${o.value === null ? "no limit" : String(o.value)}`, extra: o.expires_at ? `until ${day(o.expires_at)}` : "no end", note: o.note })),
  ].sort((a, b) => b.at.localeCompare(a.at));
  return (
    <Section
      title="AI credits"
      subtitle={`Period ${day(d.row.period_start)} to ${day(d.row.period_end)}`}
      actions={<Button variant="secondary" size="sm" onClick={() => setEditing(true)}>Change monthly</Button>}
    >
      <div className="tnum text-stat font-semibold text-ink">{c.remaining_milli == null ? "No limit" : credits(c.remaining_milli)}</div>
      <div className="text-small text-muted">left this period</div>
      {c.allowance !== null && (
        <div className="mt-3 h-2 overflow-hidden rounded-full bg-surface-3" aria-hidden>
          <div className={share >= 1 ? "h-full bg-error" : share >= 0.8 ? "h-full bg-attention-dot" : "h-full bg-primary"} style={{ width: `${share * 100}%` }} />
        </div>
      )}
      <dl className="mt-3 space-y-1.5 text-body">
        <Line label="Plan, a month" value={wholeCredits(c.plan_monthly)} />
        {c.monthly !== c.plan_monthly && <Line label="Override, a month" value={wholeCredits(c.monthly)} />}
        <Line label="Grants" value={c.granted ? `+${wholeCredits(c.granted)}` : "None"} />
        <Line label="Used" value={credits(c.used_milli)} />
      </dl>
      {d.row.waiting > 0 && (
        <div className="mt-4 flex items-center justify-between gap-3 rounded-xl bg-attention-soft px-3 py-2 text-body">
          <span>{d.row.waiting} waiting for credits</span>
          <Button variant="secondary" size="sm" busy={resume.isPending} onClick={() => resume.mutate()}>Resume all now</Button>
        </div>
      )}
      <Problem error={resume.error instanceof ApiProblem && resume.error.code === "no_credits" ? new Error(resume.error.message) : resume.error} className="mt-2" />
      <details className="mt-4">
        <summary className="min-h-8 cursor-pointer text-small font-semibold text-ink-2">Grants and overrides ({history.length})</summary>
        <ul className="mt-2 divide-y divide-line text-body">
          {history.length === 0 && <li className="py-2 text-muted">Nothing yet.</li>}
          {history.map((item) => (
            <li key={`${item.kind}-${item.id}`} className={`flex flex-wrap items-center justify-between gap-2 py-2 ${item.dead ? "text-muted line-through" : ""}`}>
              <span>
                <strong className="font-medium">{item.text}</strong> · <When iso={item.at} /> · {item.extra}
                {item.note && <> · “{item.note}”</>}
              </span>
              {!item.dead && (
                <button type="button" onClick={() => setRevoking({ kind: item.kind, id: item.id, label: item.text })} className="min-h-6 rounded-md px-2 text-small font-semibold text-error hover:bg-error-soft">
                  {item.kind === "grant" ? "Revoke" : "Undo"}
                </button>
              )}
            </li>
          ))}
        </ul>
      </details>
      <ConfirmDialog open={Boolean(revoking)} title={revoking?.kind === "grant" ? "Revoke this grant?" : "Undo this override?"} confirmLabel={revoking?.kind === "grant" ? "Revoke" : "Undo"} danger busy={revoke.isPending} onCancel={() => setRevoking(null)} onConfirm={() => revoking && revoke.mutate(revoking)}>
        {revoking?.label}. Its record stays in the history.
        <Problem error={revoke.error} className="mt-2" />
      </ConfirmDialog>
      {editing && <OverrideDialog d={d} keyName="monthly_credits" onClose={() => setEditing(false)} onDone={() => { setEditing(false); onChange(); }} />}
    </Section>
  );
}

function GettingStarted({ d }: { d: Detail }) {
  const progress = useQuery({
    queryKey: ["admin", "customer", d.row.id, "progress"],
    queryFn: () => ok(client.GET("/api/admin/customers/{workspace_id}/progress", { params: { path: { workspace_id: d.row.id } } })),
  });
  const { me } = useStaff();
  const [chosen, setChosen] = useState<Stage | null>(null);
  const [copied, setCopied] = useState(false);
  const seeker = d.row.kind === "job_seeker";
  const messages = say(d.row.kind, SELLER_MESSAGES, SEEKER_MESSAGES);
  const customer = firstName(d.members.find((m) => m.role === "admin" && m.name.trim())?.name);
  const people = { customer, staff: firstName(me?.user.name) };
  const p = progress.data;
  const summary = p ? `${messages[p.stage].label} · ${p.setup_done} of ${p.setup_total} setup steps · ${p.candidates} companies found` : "How they are getting on";
  return (
    <Section title="Getting started" subtitle={summary} fold>
      <Gate query={progress} rows={3}>
        {(p) => {
          const stage = chosen ?? p.stage;
          const text = message(messages[stage], p, people);
          return (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <Stat label="Setup steps done" value={`${p.setup_done}/${p.setup_total}`} hint={seeker ? (p.next_step ?? "Setup is done") : undefined} />
                <Stat label="First run" value={p.first_run_at ? ago(p.first_run_at) : "Not yet"} hint={p.first_run_status ?? undefined} />
                <Stat label="Companies found" value={p.candidates} />
                <Stat label={say(d.row.kind, "Leads", "Companies")} value={p.leads} />
                <Stat label="Waiting in review" value={p.in_review} />
                <Stat label={say(d.row.kind, "Emails approved", "Notes approved")} value={p.approved} />
                {seeker && <Stat label="Pages live" value={p.pages_live ?? 0} />}
                <Stat label="Last active" value={p.last_active ? ago(p.last_active) : "Never"} />
              </div>
              <div className="space-y-3 rounded-xl border border-line p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-small font-semibold text-ink-2">Check-in message</p>
                  <Segmented
                    label="Which message"
                    value={stage}
                    options={(Object.keys(messages) as Stage[]).map((s) => ({ value: s, label: messages[s].label }))}
                    onChange={(s) => {
                      setChosen(s);
                      setCopied(false);
                    }}
                  />
                </div>
                <Textarea readOnly rows={7} value={text} aria-label="Message to send" />
                <p className="text-small text-muted">
                  {customer ? `Starts with ${customer}, the first name of their admin.` : "Starts with “Hi,”: their admin has no name on record."} WhatsApp shows *words* in bold.
                </p>
                <div className="flex flex-wrap items-center justify-end gap-2">
                  <span role="status" className="text-small text-muted">{copied ? "Copied. Send it yourself on WhatsApp." : "Only to customers who agreed to be messaged there."}</span>
                  <Button variant="secondary" size="sm" onClick={() => navigator.clipboard?.writeText(text).then(() => setCopied(true), () => setCopied(false))}>
                    Copy message
                  </Button>
                </div>
              </div>
            </div>
          );
        }}
      </Gate>
    </Section>
  );
}

// ------------------------------------------------------------------ access and plan

const OVERRIDE_LABELS: Record<string, string> = {
  monthly_credits: "AI credits a month",
  seats: "People (seats)",
  mailboxes: "Mailboxes",
  active_campaigns: "Active searches",
  max_leads_per_run: "Records per run",
  max_prospect_budget: "Most they may set as budget per record (AI credits)",
};

function OverrideDialog({ d, keyName, onClose, onDone }: { d: Detail; keyName: string; onClose: () => void; onDone: () => void }) {
  const current = { monthly_credits: d.row.credits.monthly, seats: d.row.seats, mailboxes: d.row.mailbox_limit, active_campaigns: d.row.active_campaigns, max_leads_per_run: d.row.max_leads_per_run, max_prospect_budget: d.row.max_prospect_budget_credits }[keyName];
  const [unlimited, setUnlimited] = useState(current === null);
  const [text, setText] = useState(String(current ?? 0));
  const n = Number(text);
  const problem = unlimited ? undefined : text.trim() === "" ? "Enter a number, or tick No limit." : !Number.isInteger(n) || n < 0 ? "Use a whole number, 0 or more." : undefined;
  const value = n;
  const [until, setUntil] = useState("");
  const [note, setNote] = useState("");
  const save = useMutation({
    mutationFn: () => ok(client.PUT("/api/admin/customers/{workspace_id}/overrides", { params: { path: { workspace_id: d.row.id } }, body: { key: keyName, value: unlimited ? null : value, expires_at: until ? new Date(`${until}T23:59:59`).toISOString() : null, note } })),
    onSuccess: onDone,
  });
  return (
    <Dialog
      title={`${OVERRIDE_LABELS[keyName] ?? keyName} · ${d.row.name}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="primary" busy={save.isPending} disabled={Boolean(problem)} onClick={() => save.mutate()}>Set</Button>
        </>
      }
    >
      <p className="text-small text-muted">Now: {current ?? "no limit"}. This replaces the plan&rsquo;s value for this customer only.</p>
      <Check2 label="No limit" checked={unlimited} onChange={setUnlimited} />
      {!unlimited && <Field label="New limit" error={problem}>{(p) => <Input {...p} type="number" min={0} step={1} value={text} onChange={(e) => setText(e.target.value)} />}</Field>}
      <Field label="Until" hint="Optional. Empty: no end.">{(p) => <Input {...p} type="date" value={until} onChange={(e) => setUntil(e.target.value)} />}</Field>
      <NoteField value={note} onChange={setNote} />
      <Problem error={save.error} />
    </Dialog>
  );
}

const FEATURES: [string, string, string][] = [
  ["directory_bypass", "Can skip the lead directory", "May search vendors directly instead of the shared verified directory."],
  ["discovery", "Can find companies by search", "Discovery from a description of who to look for."],
  ["follow_ups", "Follow-ups", "Later follow-up messages (not built yet)."],
  ["auto_send", "Automatic sending", "Later sending without a person pressing Send (not built yet)."],
];

type Dialogs = "plan" | "extend" | "review" | "country" | "takedown" | "suspend" | "pause" | "restore" | "stop-engine" | "start-engine" | "reopen-setup" | "empty-leads" | "delete" | null;

/** Whether the worker does this customer's work by itself, and who stopped it. */
function engineWords(row: Pick<Row, "status" | "access" | "engine_stop">): string {
  const stop = row.engine_stop === "platform" ? "Stopped by staff" : row.engine_stop ? "Stopped by the customer" : null;
  if (row.status !== "active") return stop ? `Off: account not active. ${stop}.` : "Off: account not active";
  if (row.access === "read_only") return stop ? `Off: access ended. ${stop}.` : "Off: access ended";
  return stop ?? "Running";
}

/** One setting as a row: what it is now, and the one thing staff can do about it. */
function Control({ label, value, hint, children }: { label: string; value: ReactNode; hint?: ReactNode; children?: ReactNode }) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-3 first:pt-0 last:pb-0">
      <div className="min-w-0">
        <div className="text-small text-muted">{label}</div>
        <div data-value className="text-body font-medium text-ink">{value}</div>
        {hint && <div className="text-small text-muted">{hint}</div>}
      </div>
      {children && <div className="flex shrink-0 flex-wrap gap-2">{children}</div>}
    </div>
  );
}

const ACCOUNT_STATE: Record<string, string> = { active: "Open to its members", paused: "Runs paused", suspended: "Suspended" };
const countryWords = (choice: Row["country_rules"]) => (choice === "on" ? "On for this customer" : choice === "off" ? "Off for this customer" : "Same as every customer");

/** The account's settings, each with its state beside the action that changes it. */
function Controls({ d, onChange }: { d: Detail; onChange: () => void }) {
  const row = d.row;
  const [open, setOpen] = useState<Dialogs>(null);
  const gone = row.status === "deleted" || row.status === "pending_deletion";
  const close = () => setOpen(null);
  const done = () => {
    close();
    onChange();
  };
  return (
    <Section title="Controls" subtitle="Each change asks first and is recorded in the audit log.">
      <div className="divide-y divide-line">
        <Control label="Plan" value={<PlanBadge code={row.plan_code} name={row.plan_name} />}>
          <Button variant="secondary" size="sm" disabled={gone} onClick={() => setOpen("plan")}>Change plan</Button>
        </Control>
        <Control label="Access" value={<AccessPill row={row} />}>
          <Button variant="secondary" size="sm" disabled={gone} onClick={() => setOpen("extend")}>Extend access</Button>
        </Control>
        {!gone && (
          <Control label="Account" value={ACCOUNT_STATE[row.status] ?? row.status}>
            {row.status === "active" ? (
              <Button variant="secondary" size="sm" onClick={() => setOpen("pause")}>Pause all runs</Button>
            ) : (
              <Button variant="primary" size="sm" onClick={() => setOpen("restore")}>Restore</Button>
            )}
          </Control>
        )}
        {!gone && (
          <Control label="Automatic work" value={engineWords(row)}>
            {row.engine_stop ? (
              <Button variant="secondary" size="sm" onClick={() => setOpen("start-engine")}>Start automatic work</Button>
            ) : (
              row.status === "active" && <Button variant="secondary" size="sm" onClick={() => setOpen("stop-engine")}>Stop automatic work</Button>
            )}
          </Control>
        )}
        <Control label="Review hold limit" value={`Search stops at ${row.review_limit} waiting`}>
          <Button variant="secondary" size="sm" disabled={gone} aria-label="Change review hold limit" onClick={() => setOpen("review")}>Change</Button>
        </Control>
        <Control label="Country rules" value={countryWords(row.country_rules)}>
          <Button variant="secondary" size="sm" disabled={gone} aria-label="Change country rules" onClick={() => setOpen("country")}>Change</Button>
        </Control>
        {row.kind === "job_seeker" && !gone && (
          <Control label="Search report" value="Their job search report, as the person downloads it">
            <ReportDownload workspaceId={row.id} label="Download job search report" busyLabel="Making the report…" />
          </Control>
        )}
        <Control label="Setup" value="Show them the guided setup again">
          <Button variant="secondary" size="sm" disabled={gone} onClick={() => setOpen("reopen-setup")}>Reopen setup</Button>
        </Control>
      </div>
      {open === "plan" && <PlanDialog d={d} onClose={close} onDone={done} />}
      {open === "extend" && <ExtendDialog d={d} onClose={close} onDone={done} />}
      {open === "review" && <ReviewLimitDialog d={d} onClose={close} onDone={done} />}
      {open === "country" && <CountryRulesDialog d={d} onClose={close} onDone={done} />}
      <StatusConfirm d={d} to={open === "restore" ? "active" : open === "pause" ? "paused" : null} onClose={close} onDone={done} />
      {(open === "stop-engine" || open === "start-engine") && <EngineConfirm d={d} running={open === "start-engine"} onClose={close} onDone={done} />}
      {open === "reopen-setup" && <ReopenSetupConfirm d={d} onClose={close} onDone={done} />}
    </Section>
  );
}

/** What cannot be undone in a click, apart from the rest, each with a line on what it does. */
function DangerZone({ d, onChange }: { d: Detail; onChange: () => void }) {
  const row = d.row;
  const [open, setOpen] = useState<Dialogs>(null);
  if (row.status === "deleted" || row.status === "pending_deletion") return null;
  const close = () => setOpen(null);
  const done = () => {
    close();
    onChange();
  };
  return (
    <section aria-labelledby="danger-zone" className="rounded-card border border-error bg-surface p-5">
      <h2 id="danger-zone" className="text-heading font-semibold text-error">Danger zone</h2>
      <div className="mt-3 divide-y divide-line">
        {row.status !== "suspended" && (
          <Control label="Suspend" value="Close it to its members" hint="Nobody can sign in or run anything until you restore it.">
            <Button variant="danger" size="sm" onClick={() => setOpen("suspend")}>Suspend</Button>
          </Control>
        )}
        {row.kind === "job_seeker" && (
          <Control label="Public page" value="Take one page offline" hint="By its link; the rest of their pages stay up.">
            <Button variant="danger" size="sm" onClick={() => setOpen("takedown")}>Take down a public page</Button>
          </Control>
        )}
        <Control label="Leads" value={`Delete all ${row.leads.toLocaleString()}`} hint="Profile, campaigns, mailboxes, settings and opt-outs are kept. Stop automatic work first.">
          <Button variant="danger" size="sm" onClick={() => setOpen("empty-leads")}>Empty all leads</Button>
        </Control>
        <Control label="Customer" value="Delete the workspace" hint="Closed now, deleted after 30 days; until then it can be restored.">
          <Button variant="danger" size="sm" onClick={() => setOpen("delete")}>Delete the customer</Button>
        </Control>
      </div>
      {open === "takedown" && <TakeDown d={d} onClose={close} />}
      <StatusConfirm d={d} to={open === "suspend" ? "suspended" : null} onClose={close} onDone={done} />
      {open === "empty-leads" && <EmptyLeadsConfirm d={d} onClose={close} onDone={done} />}
      {open === "delete" && <DeleteConfirm d={d} onClose={close} onDone={done} />}
    </section>
  );
}

/** What the plan allows and which features are on, with every change made for this customer. */
function PlanAndLimits({ d, onChange }: { d: Detail; onChange: () => void }) {
  const row = d.row;
  const [edit, setEdit] = useState<string | null>(null);
  const toggle = useMutation({
    mutationFn: (v: { feature: string; on: boolean }) => ok(client.PUT("/api/admin/customers/{workspace_id}/overrides", { params: { path: { workspace_id: row.id } }, body: { key: `feature.${v.feature}`, value: v.on, note: "set in the console" } })),
    onSuccess: onChange,
  });
  const numbers: [string, number | null][] = [
    ["seats", row.seats],
    ["mailboxes", row.mailbox_limit],
    ["active_campaigns", row.active_campaigns],
    ["max_leads_per_run", row.max_leads_per_run],
    ["max_prospect_budget", row.max_prospect_budget_credits],
  ];
  const gone = row.status === "deleted" || row.status === "pending_deletion";
  const overrides = d.overrides.filter((o) => o.key !== "monthly_credits").sort((a, b) => b.created_at.localeCompare(a.created_at));
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Section title="Allowances" subtitle={`From the ${row.plan_name} plan, unless changed for this customer.`}>
        <Table>
          <tbody>
            {numbers.map(([key, value]) => (
              <tr key={key}>
                <Td label="Allowance" className="font-medium">{OVERRIDE_LABELS[key]}</Td>
                <Td label="Limit" className="tnum whitespace-nowrap">{value ?? "No limit"}</Td>
                <Td className="text-right max-sm:justify-end">
                  <Button variant="tertiary" size="sm" disabled={gone} onClick={() => setEdit(key)}>Edit</Button>
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
        <OverrideHistory d={d} overrides={overrides} onChange={onChange} />
      </Section>
      <Section title="Features" subtitle="Switch a capability on or off for this customer.">
        <ul className="space-y-3">
          {FEATURES.map(([key, label, why]) => (
            <li key={key}>
              <Check2 label={label} hint={why} checked={row.features.includes(key)} disabled={toggle.isPending || gone} onChange={(on) => toggle.mutate({ feature: key, on })} />
            </li>
          ))}
        </ul>
        <Problem error={toggle.error} className="mt-2" />
      </Section>
      {edit && <OverrideDialog d={d} keyName={edit} onClose={() => setEdit(null)} onDone={() => { setEdit(null); onChange(); }} />}
    </div>
  );
}

function PlanDialog({ d, onClose, onDone }: { d: Detail; onClose: () => void; onDone: () => void }) {
  const plans = useQuery({ queryKey: ["admin", "plans"], queryFn: () => ok(client.GET("/api/admin/plans")) });
  const [plan, setPlan] = useState(d.row.plan_code);
  const [note, setNote] = useState("");
  const change = useMutation({
    mutationFn: () => ok(client.PATCH("/api/admin/customers/{workspace_id}/plan", { params: { path: { workspace_id: d.row.id } }, body: { plan, note } })),
    onSuccess: onDone,
  });
  const chosen = plans.data?.plans.find((p) => p.code === plan);
  return (
    <Dialog
      title={`Change plan · ${d.row.name}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="primary" busy={change.isPending} disabled={plan === d.row.plan_code} onClick={() => change.mutate()}>Change plan</Button>
        </>
      }
    >
      <Field label="Plan">
        {(p) => (
          <Select {...p} value={plan} onChange={(e) => setPlan(e.target.value)}>
            {plans.data?.plans.map((pl) => (
              <option key={pl.code} value={pl.code}>{pl.name}</option>
            ))}
            <option value="unlimited">Unlimited</option>
          </Select>
        )}
      </Field>
      {chosen && (
        <p className="text-small text-muted">
          {chosen.name}: {wholeCredits(chosen.monthly_credits)} a month; {chosen.seats ?? "any number of"} people, {chosen.mailboxes ?? "any number of"} mailboxes. Their own overrides and grants stay.
        </p>
      )}
      <NoteField value={note} onChange={setNote} />
      <Problem error={change.error} />
    </Dialog>
  );
}

function ReviewLimitDialog({ d, onClose, onDone }: { d: Detail; onClose: () => void; onDone: () => void }) {
  const [limit, setLimit] = useState(String(d.row.review_limit));
  const [note, setNote] = useState("");
  const value = Number(limit);
  const valid = Number.isInteger(value) && value >= 1 && value <= 500;
  const change = useMutation({
    mutationFn: () => ok(client.PUT("/api/admin/customers/{workspace_id}/review-limit", { params: { path: { workspace_id: d.row.id } }, body: { limit: value, note } })),
    onSuccess: onDone,
  });
  return (
    <Dialog
      title={`Review hold limit · ${d.row.name}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="primary" busy={change.isPending} disabled={!valid || value === d.row.review_limit} onClick={() => change.mutate()}>Save</Button>
        </>
      }
    >
      <Field label="Stop searching while this many wait for them" hint="No automatic search while this many drafts wait; it resumes below. 1 to 500. Their admins see the same setting and may change it.">
        {(p) => <Input {...p} type="number" min={1} max={500} value={limit} onChange={(e) => setLimit(e.target.value)} />}
      </Field>
      <NoteField value={note} onChange={setNote} />
      <Problem error={change.error} />
    </Dialog>
  );
}

function CountryRulesDialog({ d, onClose, onDone }: { d: Detail; onClose: () => void; onDone: () => void }) {
  const [choice, setChoice] = useState<"platform" | "on" | "off">(d.row.country_rules ?? "platform");
  const [note, setNote] = useState("");
  const settings = useQuery({ queryKey: ["admin", "settings"], queryFn: () => ok(client.GET("/api/admin/settings")) });
  const change = useMutation({
    mutationFn: () => ok(client.PUT("/api/admin/customers/{workspace_id}/country-rules", { params: { path: { workspace_id: d.row.id } }, body: { choice: choice === "platform" ? null : choice, note } })),
    onSuccess: onDone,
  });
  const everyone = settings.data ? ` (now ${settings.data.country_rules_enabled ? "on" : "off"})` : "";
  return (
    <Dialog
      title={`Country rules · ${d.row.name}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="primary" busy={change.isPending} disabled={choice === (d.row.country_rules ?? "platform")} onClick={() => change.mutate()}>Save</Button>
        </>
      }
    >
      <Field label="Country rules for this customer">
        {(p) => (
          <Select {...p} value={choice} onChange={(e) => setChoice(e.target.value as typeof choice)}>
            <option value="platform">Same as every customer{everyone}</option>
            <option value="off">Off</option>
            <option value="on">On</option>
          </Select>
        )}
      </Field>
      <p className="text-small text-muted">Off: nothing is held or blocked by its country; held items go on when someone there presses Release on Do not contact. On: items are checked, and their admins may still switch the rules off.</p>
      {d.row.kind === "job_seeker" && choice === "on" && <Notice tone="warn" title="A postal address may be missing">Some countries&rsquo; footers need one. A job seeker&rsquo;s setup does not ask for it, so notes to those countries stop until they add it in Settings.</Notice>}
      <NoteField value={note} onChange={setNote} />
      <Problem error={change.error} />
    </Dialog>
  );
}

/** Staff take one public page offline by its link. A first step collects the link, the second asks. */
function TakeDown({ d, onClose }: { d: Detail; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [address, setAddress] = useState("");
  const [asking, setAsking] = useState(false);
  const takeDown = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/pages/withdraw", { params: { path: { workspace_id: d.row.id } }, body: { address: address.trim() } })),
    onSuccess: () => {
      setAsking(false);
      void queryClient.invalidateQueries({ queryKey: ["admin"] });
    },
  });
  return (
    <>
      <Dialog
        title={`Take down a public page · ${d.row.name}`}
        onClose={onClose}
        footer={
          takeDown.isSuccess ? (
            <Button variant="primary" onClick={onClose}>Done</Button>
          ) : (
            <>
              <Button variant="secondary" onClick={onClose}>Cancel</Button>
              <Button variant="danger" disabled={!address.trim()} onClick={() => setAsking(true)}>Take it down</Button>
            </>
          )
        }
      >
        {takeDown.isSuccess ? (
          <p role="status" className="text-body">{takeDown.data.company_name ? <>The page for <strong>{takeDown.data.company_name}</strong></> : "That page"} is down. Its link no longer opens.</p>
        ) : (
          <>
            <Field label="Link to the page" hint="Paste the whole address, as it was sent.">{(p) => <Input {...p} type="url" value={address} onChange={(e) => setAddress(e.target.value)} autoFocus />}</Field>
            <p className="text-small text-muted">Only this page goes down, at once. They can publish a new one; to stop that, suspend the customer. It is recorded in the audit log.</p>
          </>
        )}
      </Dialog>
      <ConfirmDialog open={asking} title="Take this page down?" confirmLabel="Take it down" danger busy={takeDown.isPending} onCancel={() => setAsking(false)} onConfirm={() => takeDown.mutate()}>
        Anyone with the link sees &ldquo;not found&rdquo; from now on.
        <Problem error={takeDown.error} className="mt-2" />
      </ConfirmDialog>
    </>
  );
}

const STATUS_WORDS = {
  active: {
    title: "Restore",
    confirm: "Restore",
    effect: "People can work normally and runs go again. A stop of automatic work stays until it is started.",
    pages: "Their published pages are online again, at the same links.",
  },
  paused: {
    title: "Pause all runs for",
    confirm: "Pause all runs",
    effect: "Nothing runs for them: no research or writing, not even a run they start, and their mailboxes are not checked for replies, opt-outs or bounces. They can still sign in. To stop only the automatic work, use Stop automatic work.",
    pages: "Their public pages go offline too, until you restore the customer.",
  },
  suspended: {
    title: "Suspend",
    confirm: "Suspend",
    effect: "Nobody in it can use the workspace and everyone is signed out now. Nothing runs and nothing is deleted.",
    pages: "Their public pages go offline now and come back on restore, so take down a bad page first.",
  },
};

function StatusConfirm({ d, to, onClose, onDone }: { d: Detail; to: "active" | "paused" | "suspended" | null; onClose: () => void; onDone: () => void }) {
  const [note, setNote] = useState("");
  const change = useMutation({
    mutationFn: (status: "active" | "paused" | "suspended") => ok(client.PATCH("/api/admin/customers/{workspace_id}/status", { params: { path: { workspace_id: d.row.id } }, body: { status, note } })),
    onSuccess: onDone,
  });
  const words = STATUS_WORDS[to ?? "active"];
  return (
    <ConfirmDialog
      open={to !== null}
      title={`${words.title} ${d.row.name}?`}
      confirmLabel={words.confirm}
      danger={to === "suspended"}
      busy={change.isPending}
      onCancel={onClose}
      onConfirm={() => to && change.mutate(to)}
    >
      {words.effect}
      {d.row.kind === "job_seeker" && ` ${words.pages}`}
      <div className="mt-3"><NoteField value={note} onChange={setNote} /></div>
      <Problem error={change.error} className="mt-2" />
    </ConfirmDialog>
  );
}

/** Stop or start a customer's automatic work (``AdminService.set_engine``). A staff stop is lifted only by staff. */
function EngineConfirm({ d, running, onClose, onDone }: { d: Detail; running: boolean; onClose: () => void; onDone: () => void }) {
  const [note, setNote] = useState("");
  const change = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/engine", { params: { path: { workspace_id: d.row.id } }, body: { running, note } })),
    onSuccess: onDone,
  });
  return (
    <ConfirmDialog
      open
      title={`${running ? "Start" : "Stop"} automatic work for ${d.row.name}?`}
      confirmLabel={running ? "Start automatic work" : "Stop automatic work"}
      danger={!running}
      busy={change.isPending}
      onCancel={onClose}
      onConfirm={() => change.mutate()}
    >
      {running ? (
        <>Research, writing, retries and automatic search run by themselves again.{d.row.engine_stop === "workspace" && " Their own admins stopped it, so check with them first."}</>
      ) : (
        <>
          <span className="block"><strong className="font-semibold">Stops:</strong> research, writing, retries, automatic search and automatic approval.</span>
          <span className="mt-1 block"><strong className="font-semibold">Still runs:</strong> runs they start by hand, Sent sync, opt-outs, bounces and mailbox checks.</span>
          <span className="mt-1 block">Only staff can start it again.</span>
        </>
      )}
      <div className="mt-3"><NoteField value={note} onChange={setNote} /></div>
      <Problem error={change.error} className="mt-2" />
    </ConfirmDialog>
  );
}

/** Open a customer's guided setup again from step 1 (``AdminService.reopen_setup``). Deletes nothing. */
function ReopenSetupConfirm({ d, onClose, onDone }: { d: Detail; onClose: () => void; onDone: () => void }) {
  const [note, setNote] = useState("");
  const change = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/reopen-setup", { params: { path: { workspace_id: d.row.id } }, body: { note } })),
    onSuccess: onDone,
  });
  return (
    <ConfirmDialog
      open
      title={`Reopen setup for ${d.row.name}?`}
      confirmLabel="Reopen setup"
      busy={change.isPending}
      onCancel={onClose}
      onConfirm={() => change.mutate()}
    >
      Their guided setup opens again from step 1, with every step filled from what they saved. Nothing is deleted. Their workspace admin lands on setup the next time they open the app, and every page leads back to it until they finish.
      <div className="mt-3"><NoteField value={note} onChange={setNote} /></div>
      <Problem error={change.error} className="mt-2" />
    </ConfirmDialog>
  );
}

/**
 * Delete every lead of a customer to start fresh from their current profile
 * (``AdminService.empty_leads``). Staff only; typed confirmation; refused while a run is active.
 */
function EmptyLeadsConfirm({ d, onClose, onDone }: { d: Detail; onClose: () => void; onDone: () => void }) {
  const [typed, setTyped] = useState("");
  const [note, setNote] = useState("");
  const [result, setResult] = useState<number | null>(null);
  const change = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/empty-leads", { params: { path: { workspace_id: d.row.id } }, body: { confirm: typed, note } })),
    onSuccess: (r) => setResult(r.companies),
  });
  if (result !== null)
    return (
      <ConfirmDialog open title={`${d.row.name}: leads emptied`} confirmLabel="Done" onCancel={onDone} onConfirm={onDone}>
        {result.toLocaleString()} {result === 1 ? "lead was" : "leads were"} deleted with everything found for them. Their profile, campaigns, mailboxes and opt-outs are kept. Start automatic work again when they are ready.
      </ConfirmDialog>
    );
  return (
    <ConfirmDialog
      open
      title={`Empty all leads of ${d.row.name}?`}
      confirmLabel="Delete every lead"
      danger
      busy={change.isPending}
      onCancel={onClose}
      onConfirm={() => change.mutate()}
    >
      <span className="block"><strong className="font-semibold">Deletes, for good:</strong> {d.row.leads.toLocaleString()} {d.row.leads === 1 ? "lead" : "leads"}, with their people, emails, drafts not yet saved to a mailbox, LinkedIn messages, notes, activity, screened companies and past runs. Published proof pages go offline.</span>
      <span className="mt-1 block"><strong className="font-semibold">Keeps:</strong> the profile and its earlier versions, campaigns and brief, résumé and links, mailboxes, settings, plan and credits, and every opt-out. Drafts already in their mailbox stay there.</span>
      <span className="mt-1 block">Stop their automatic work first (it is refused until then, and while a run is working), and start it again afterwards. Everyone who opted out stays suppressed, by address and LinkedIn profile.</span>
      <label className="mt-3 block text-small text-ink-2">
        Type <strong className="font-mono">{d.row.slug}</strong> to confirm
        <input value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" spellCheck={false} className="mt-1 block w-full rounded-lg border border-line bg-surface px-3 py-2 text-body text-ink" aria-label={`Type ${d.row.slug} to confirm`} />
      </label>
      <div className="mt-3"><NoteField value={note} onChange={setNote} /></div>
      <Problem error={change.error} className="mt-2" />
    </ConfirmDialog>
  );
}

const overrideName = (key: string) =>
  key.startsWith("feature.") ? (FEATURES.find(([f]) => `feature.${f}` === key)?.[1] ?? key.slice(8).replaceAll("_", " ")) : (OVERRIDE_LABELS[key] ?? key.replaceAll("_", " "));
const overrideValue = (value: number | boolean | null) => (value === null ? "No limit" : typeof value === "boolean" ? (value ? "On" : "Off") : String(value));

/** Every change made for this customer apart from monthly credits (those are on the AI credits card), with Undo. */
function OverrideHistory({ d, overrides, onChange }: { d: Detail; overrides: Detail["overrides"]; onChange: () => void }) {
  const [undoing, setUndoing] = useState<{ id: string; label: string } | null>(null);
  const undo = useMutation({
    mutationFn: (id: string) => ok(client.DELETE("/api/admin/customers/{workspace_id}/overrides/{override_id}", { params: { path: { workspace_id: d.row.id, override_id: id } } })),
    onSuccess: () => {
      setUndoing(null);
      onChange();
    },
  });
  const live = overrides.filter((o) => !o.revoked_at).length;
  return (
    <>
      <details className="mt-4">
        <summary className="min-h-8 cursor-pointer text-small font-semibold text-ink-2">Changes for this customer ({live})</summary>
        <ul className="mt-2 divide-y divide-line text-body">
          {overrides.length === 0 && <li className="py-2 text-muted">None.</li>}
          {overrides.map((o) => {
            const label = `${overrideName(o.key)}: ${overrideValue(o.value)}`;
            return (
              <li key={o.id} className={`flex flex-wrap items-center justify-between gap-2 py-2 ${o.revoked_at ? "text-muted line-through" : ""}`}>
                <span>
                  <strong className="font-medium">{label}</strong> · <When iso={o.created_at} /> · {o.expires_at ? `until ${day(o.expires_at)}` : "no end"}
                  {o.note && <> · “{o.note}”</>}
                </span>
                {!o.revoked_at && (
                  <button type="button" onClick={() => setUndoing({ id: o.id, label })} className="min-h-6 rounded-md px-2 text-small font-semibold text-error hover:bg-error-soft">
                    Undo
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      </details>
      <ConfirmDialog open={Boolean(undoing)} title="Undo this change?" confirmLabel="Undo" danger busy={undo.isPending} onCancel={() => setUndoing(null)} onConfirm={() => undoing && undo.mutate(undoing.id)}>
        {undoing?.label}. Its record stays in the history.
        <Problem error={undo.error} className="mt-2" />
      </ConfirmDialog>
    </>
  );
}

function DeleteConfirm({ d, onClose, onDone }: { d: Detail; onClose: () => void; onDone: () => void }) {
  const [now, setNow] = useState(false);
  const [note, setNote] = useState("");
  const [confirm, setConfirm] = useState("");
  const remove = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/delete", { params: { path: { workspace_id: d.row.id } }, body: { confirm, now, note } })),
    onSuccess: onDone,
  });
  // The typed name is the customer's own, so this keeps its own field next to the options.
  return (
    <Dialog
      title={`Delete ${d.row.name}?`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={remove.isPending}>Cancel</Button>
          <Button variant="danger" busy={remove.isPending} disabled={confirm.trim() !== d.row.name.trim()} onClick={() => remove.mutate()}>
            {now ? "Delete now" : "Delete in 30 days"}
          </Button>
        </>
      }
    >
      <p className="text-body text-ink-2">
        The workspace closes now and everyone in it is signed out. After 30 days its {say(d.row.kind, "leads, emails", "profile, sources, companies, notes")}, mailboxes and settings are deleted for good; until then you can restore it. Members keep their accounts and can ask for a new workspace.
        {d.row.kind === "job_seeker" && " Their public pages stop answering now."}
      </p>
      <Field label={`Type “${d.row.name}” to confirm`}>{(p) => <Input {...p} value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="off" />}</Field>
      <Check2 label="Delete everything now, without the 30 days to restore it" checked={now} onChange={setNow} />
      <NoteField value={note} onChange={setNote} />
      <Problem error={remove.error} />
    </Dialog>
  );
}

// ------------------------------------------------------------------ people, mailboxes, activity

function People({ d, onChange }: { d: Detail; onChange: () => void }) {
  const base = { workspace_id: d.row.id };
  const [removing, setRemoving] = useState<{ id: string; label: string } | null>(null);
  const [changing, setChanging] = useState<{ id: string; label: string; role: "admin" | "member" } | null>(null);
  const role = useMutation({
    mutationFn: async (v: { id: string; role: "admin" | "member" }) => {
      const r = await client.PATCH("/api/admin/customers/{workspace_id}/members/{user_id}", { params: { path: { ...base, user_id: v.id } }, body: { role: v.role } });
      if (!r.response.ok) throw new Error("That change was refused: a workspace keeps at least one admin.");
    },
    onSuccess: () => {
      setChanging(null);
      onChange();
    },
  });
  const remove = useMutation({
    mutationFn: async (id: string) => {
      const r = await client.DELETE("/api/admin/customers/{workspace_id}/members/{user_id}", { params: { path: { ...base, user_id: id } } });
      if (!r.response.ok) throw new Error("That change was refused: a workspace keeps at least one admin.");
    },
    onSuccess: () => {
      setRemoving(null);
      onChange();
    },
  });
  return (
    <Section title="People" subtitle="Who can sign in to this workspace. Changes here are recorded in the audit log.">
      <Table>
        <thead>
          <tr>
            <Th>Person</Th>
            <Th>Role</Th>
            <Th>Last signed in</Th>
            <Th><span className="sr-only">Actions</span></Th>
          </tr>
        </thead>
        <tbody>
          {d.members.map((m) => (
            <tr key={m.user_id}>
              <Td label="Person">
                <span className="font-medium">{m.name || m.email}</span>
                {m.name && <span className="block text-label text-muted">{m.email}</span>}
              </Td>
              <Td label="Role">
                <Select aria-label={`Role of ${m.email}`} value={m.role} onChange={(e) => setChanging({ id: m.user_id, label: m.email, role: e.target.value as "admin" | "member" })} className="w-36">
                  <option value="admin">Admin</option>
                  <option value="member">Member</option>
                </Select>
              </Td>
              <Td label="Last signed in" className="text-muted"><When iso={m.last_login_at} time /></Td>
              <Td className="text-right max-sm:justify-end">
                <button type="button" onClick={() => setRemoving({ id: m.user_id, label: m.email })} className="min-h-8 rounded-md px-2 text-small font-semibold text-error hover:bg-error-soft">
                  Remove
                </button>
              </Td>
            </tr>
          ))}
        </tbody>
      </Table>
      <ConfirmDialog open={Boolean(changing)} title={`Make ${changing?.label ?? ""} ${changing?.role === "admin" ? "an admin" : "a member"}?`} confirmLabel="Change role" busy={role.isPending} onCancel={() => setChanging(null)} onConfirm={() => changing && role.mutate(changing)}>
        {changing?.role === "admin" ? "An admin manages the team, mailboxes and settings." : "A member can work but not manage the team, mailboxes or settings."}
        <Problem error={role.error} className="mt-2" />
      </ConfirmDialog>
      <ConfirmDialog open={Boolean(removing)} title={`Remove ${removing?.label ?? ""}?`} confirmLabel="Remove" danger busy={remove.isPending} onCancel={() => setRemoving(null)} onConfirm={() => removing && remove.mutate(removing.id)}>
        They lose access to this workspace at once. Their {say(d.row.kind, "leads", "companies")} and work stay.
        <Problem error={remove.error} className="mt-2" />
      </ConfirmDialog>
    </Section>
  );
}

function SignInHelp({ workspaceId }: { workspaceId: string }) {
  const path = { workspace_id: workspaceId };
  const states = useQuery({
    queryKey: ["admin", "customer", workspaceId, "access"],
    queryFn: () => ok(client.GET("/api/admin/customers/{workspace_id}/access-states", { params: { path } })),
  });
  const [sent, setSent] = useState<string | null>(null);
  const send = useMutation({
    mutationFn: async (v: { kind: "account" | "invitation"; id: string }) => {
      setSent(null);
      const r =
        v.kind === "invitation"
          ? await client.POST("/api/admin/customers/{workspace_id}/invitations/{invitation_id}/resend", { params: { path: { ...path, invitation_id: v.id } } })
          : await client.POST("/api/admin/customers/{workspace_id}/members/{user_id}/password-reset", { params: { path: { ...path, user_id: v.id } } });
      if (!r.response.ok) {
        const body = (await r.response.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(body?.detail ?? "That did not work. Try again in a minute.");
      }
      setSent(v.kind === "invitation" ? "Invitation sent again. The earlier link no longer works." : "Password reset link sent.");
    },
  });
  const rows = states.data ?? [];
  if (rows.length === 0) return null;
  return (
    <Section title="Sign-in help" subtitle="For the customer's admins. Each send is recorded in the audit log.">
      <ul className="divide-y divide-line">
        {rows.map((r) => (
          <li key={`${r.kind}-${r.id}`} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <span>
              <span className="font-medium">{r.email}</span>
              <span className="block text-label text-muted">{r.state}</span>
            </span>
            {r.can_send && (
              <Button variant="secondary" disabled={send.isPending} onClick={() => send.mutate({ kind: r.kind, id: r.id })}>
                {r.kind === "invitation" ? "Resend invitation" : "Send password reset"}
              </Button>
            )}
          </li>
        ))}
      </ul>
      {sent && <p role="status" className="mt-2 text-small text-muted">{sent}</p>}
      <Problem error={send.error} className="mt-2" />
    </Section>
  );
}

function Mailboxes({ d, onChange }: { d: Detail; onChange: () => void }) {
  const [asking, setAsking] = useState<{ id: string; address: string } | null>(null);
  const reconnect = useMutation({
    mutationFn: async (id: string) => {
      const r = await client.POST("/api/admin/customers/{workspace_id}/mailboxes/{mailbox_id}/reconnect", { params: { path: { workspace_id: d.row.id, mailbox_id: id } } });
      if (!r.response.ok) throw new Error("That did not work.");
    },
    onSuccess: () => {
      setAsking(null);
      onChange();
    },
  });
  return (
    <Section title="Mailboxes" subtitle="Addresses and health only; the customer connects and manages them.">
      {d.mailboxes.length === 0 ? (
        <p className="text-body text-muted">None connected.</p>
      ) : (
        <ul className="space-y-3">
          {d.mailboxes.map((m) => (
            <li key={m.id} className="rounded-xl border border-line p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold">{m.address} <span className="font-normal text-muted">· {m.gateway}</span></span>
                {m.status === "active" ? <Pill tone="good">Connected</Pill> : <Pill tone="error">Needs reconnecting</Pill>}
              </div>
              <div className="mt-1 text-small text-muted">
                DNS: {m.dns_ok === null ? "Not checked" : m.dns_ok ? "OK" : "Problems"} · Last checked {m.last_checked_at ? ago(m.last_checked_at) : "never"}
              </div>
              {m.status !== "needs_reconnect" && (
                <div className="mt-3 border-t border-line pt-3">
                  <button type="button" onClick={() => setAsking({ id: m.id, address: m.address })} className="min-h-8 rounded-md px-2 text-small font-semibold text-error hover:bg-error-soft">
                    Force reconnect
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      <ConfirmDialog open={Boolean(asking)} title={`Make ${asking?.address ?? ""} reconnect?`} confirmLabel="Force reconnect" danger busy={reconnect.isPending} onCancel={() => setAsking(null)} onConfirm={() => asking && reconnect.mutate(asking.id)}>
        Nothing is saved through this mailbox until the customer signs in to it again. Use it when a token may have leaked.
        <Problem error={reconnect.error} className="mt-2" />
      </ConfirmDialog>
    </Section>
  );
}

function Activity({ d }: { d: Detail }) {
  return (
    <Section title="Activity" subtitle="Admin actions on this customer and its key events.">
      {d.activity.length === 0 ? (
        <p className="text-body text-muted">Nothing yet.</p>
      ) : (
        <ul className="divide-y divide-line text-body">
          {d.activity.map((a) => (
            <li key={a.id} className="flex flex-wrap items-baseline gap-x-2 py-1.5">
              <When iso={a.at} time />
              <strong className="font-medium">{a.action.replaceAll("_", " ")}</strong>
              {a.actor && <span className="text-muted">by {a.actor}</span>}
              {a.note && <span className="text-muted">· “{a.note}”</span>}
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
