/** One customer: its plan and use, limits and credits, access and features, people, mailboxes
 * and history. Every change asks for confirmation, takes an optional note, and is audited. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ExternalLink } from "lucide-react";
import { useState, type ReactNode } from "react";
import { ApiProblem, client, ok, type Schemas } from "../api/client";
import { useMe } from "../app/session";
import { Button, Callout, Card, Checkbox, Confirm, Dialog, Field, Input, Menu, PageHeader, Problem, QueryState, Segmented, Select, Stat, Table, Tabs, Td, Textarea, Th } from "../ui/compat";
import { ago, credits, usd, wholeCredits } from "../lib/format";
import { KIND_NAME, sayFor, wordsFor, type Kind } from "../lib/words";
import { AccessPill, Pill, UseBar, When, stepName } from "./bits";
import { A, useId } from "./nav";

type Detail = Schemas["CustomerDetailOut"];
type Tab = "overview" | "limits" | "access" | "members" | "mailboxes" | "activity";

export function CustomerPage() {
  const id = useId();
  const [tab, setTab] = useState<Tab>("overview");
  const queryClient = useQueryClient();
  const detail = useQuery({ queryKey: ["admin", "customer", id], queryFn: () => ok(client.GET("/api/admin/customers/{workspace_id}", { params: { path: { workspace_id: id } } })) });
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["admin"] });
  return (
    <>
      <A to="/customers" className="mb-2 inline-flex items-center gap-1 text-small font-semibold text-muted hover:text-ink">
        <ArrowLeft className="size-3.5" aria-hidden /> Customers
      </A>
      <QueryState query={detail} rows={6}>
        {(d) => (
          <>
            <Header d={d} onChange={refresh} />
            <Tabs
              label="Customer"
              tabs={[
                ["overview", "Overview"],
                ["limits", "Limits and credits"],
                ["access", "Access and features"],
                ["members", `Members (${d.members.length})`],
                ["mailboxes", `Mailboxes (${d.mailboxes.length})`],
                ["activity", "Activity"],
              ]}
              value={tab}
              onChange={setTab}
            >
              {tab === "overview" && <Overview d={d} onChange={refresh} />}
              {tab === "limits" && <Limits d={d} onChange={refresh} />}
              {tab === "access" && <Access d={d} onChange={refresh} />}
              {tab === "members" && <Members d={d} onChange={refresh} />}
              {tab === "mailboxes" && <Mailboxes d={d} onChange={refresh} />}
              {tab === "activity" && <Activity d={d} />}
            </Tabs>
          </>
        )}
      </QueryState>
    </>
  );
}

// ------------------------------------------------------------------ header and actions

type Action = "grant" | "extend" | "plan" | "status" | "engine" | "country-rules" | "review-limit" | "take-down" | "delete" | null;

function Header({ d, onChange }: { d: Detail; onChange: () => void }) {
  const me = useMe();
  const [action, setAction] = useState<Action>(null);
  const [status, setStatus] = useState<"active" | "paused" | "suspended">("paused");
  const row = d.row;
  const say = sayFor(row.kind);
  const close = () => setAction(null);
  const done = () => {
    close();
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
            <Pill tone="muted">{KIND_NAME[row.kind ?? "seller"]}</Pill>
            <Pill tone="muted">{row.plan_name}</Pill>
            <AccessPill row={row} />
            {row.engine_stop && <Pill tone="attention">{row.engine_stop === "platform" ? "Automatic work stopped by staff" : "Automatic work stopped by the customer"}</Pill>}
            {row.country_rules && <Pill tone="muted">Country rules {row.country_rules}</Pill>}
            <span>
              {row.members} member{row.members === 1 ? "" : "s"} · {row.mailboxes} mailbox{row.mailboxes === 1 ? "" : "es"} · {credits(row.credits_milli)} used this month ({usd(row.cost_micro_usd)} platform cost)
            </span>
          </span>
        }
        actions={
          <div data-tour="admin-customer-actions" className="flex flex-wrap items-center gap-2">
            <Button onClick={() => setAction("grant")}>Grant AI credits</Button>
            <Button variant="secondary" onClick={() => setAction("extend")}>
              Extend access
            </Button>
            {me.data?.user.platform_role === "superadmin" && (
              <a href={`/w/${row.slug}/`} className="inline-flex h-8 items-center gap-1 rounded-lg border border-line-strong px-3 text-body font-semibold hover:bg-surface-2">
                Open workspace <ExternalLink className="size-3.5" aria-hidden />
              </a>
            )}
            <Menu
              label="More actions"
              buttonClassName="inline-flex h-8 items-center rounded-lg border border-line-strong px-3 text-body font-semibold hover:bg-surface-2"
              button={<>More ▾</>}
              items={[
                { label: "Change plan", onSelect: () => setAction("plan") },
                { label: "Stop while Review holds", onSelect: () => setAction("review-limit") },
                { label: "Country rules", onSelect: () => setAction("country-rules") },
                ...(row.kind === "job_seeker" && row.status !== "deleted" ? [{ label: "Take down a public page", tone: "danger" as const, onSelect: () => setAction("take-down") }] : []),
                ...(row.status === "active"
                  ? [
                      { label: row.engine_stop ? "Start automatic work" : "Stop automatic work", onSelect: () => setAction("engine") },
                      { label: "Pause all runs", onSelect: () => { setStatus("paused"); setAction("status"); } },
                      { label: "Suspend the customer", tone: "danger" as const, onSelect: () => { setStatus("suspended"); setAction("status"); } },
                    ]
                  : row.status === "paused" || row.status === "suspended"
                    ? [{ label: "Make it active again", onSelect: () => { setStatus("active"); setAction("status"); } }]
                    : []),
                ...(row.status === "pending_deletion" || row.status === "deleted"
                  ? []
                  : [{ label: "Delete the customer", tone: "danger" as const, onSelect: () => setAction("delete") }]),
              ]}
            />
          </div>
        }
      />
      {row.status === "pending_deletion" && <DeletionBanner d={d} onChange={onChange} />}
      {row.status === "deleted" && (
        <Callout tone="error" title="Deleted" className="mb-4">
          {say("Its leads, mailboxes and settings are gone.", "Their profile, sources, companies, public pages, mailboxes and settings are gone.")} Its plan, credits, costs and history are kept for the books. Former members keep their accounts and can ask for a new workspace.
        </Callout>
      )}
      {d.requests.length > 0 && row.open_request && <RequestBanner d={d} onChange={onChange} />}
      {action === "grant" && <GrantDialog d={d} onClose={close} onDone={done} />}
      {action === "engine" && <EngineDialog d={d} onClose={close} onDone={done} />}
      {action === "review-limit" && <ReviewLimitDialog d={d} onClose={close} onDone={done} />}
      {action === "country-rules" && <CountryRulesDialog d={d} onClose={close} onDone={done} />}
      {action === "take-down" && <TakeDownDialog d={d} onClose={close} />}
      {action === "extend" && <ExtendDialog d={d} onClose={close} onDone={done} />}
      {action === "plan" && <PlanDialog d={d} onClose={close} onDone={done} />}
      {action === "status" && <StatusDialog d={d} to={status} onClose={close} onDone={done} />}
      {action === "delete" && <DeleteDialog d={d} onClose={close} onDone={done} />}
    </>
  );
}

function DeletionBanner({ d, onChange }: { d: Detail; onChange: () => void }) {
  const restore = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/restore", { params: { path: { workspace_id: d.row.id } } })),
    onSuccess: onChange,
  });
  const due = d.row.deletion_due_at ? new Date(d.row.deletion_due_at).toLocaleDateString() : "the due date";
  return (
    <Callout tone="error" title="Waiting to be deleted" className="mb-4">
      <span>Closed to its members. Everything is deleted on {due}; until then you can restore it.</span>
      <div className="mt-2">
        <Button size="sm" variant="secondary" busy={restore.isPending} onClick={() => restore.mutate()}>
          Restore the customer
        </Button>
      </div>
      <Problem error={restore.error} className="mt-2" />
    </Callout>
  );
}

function DeleteDialog({ d, onClose, onDone }: { d: Detail; onClose: () => void; onDone: () => void }) {
  const say = sayFor(d.row.kind);
  const [confirm, setConfirm] = useState("");
  const [now, setNow] = useState(false);
  const [note, setNote] = useState("");
  const remove = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/delete", { params: { path: { workspace_id: d.row.id } }, body: { confirm, now, note } })),
    onSuccess: onDone,
  });
  return (
    <Dialog
      title={`Delete · ${d.row.name}`}
      tone="danger"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="danger" busy={remove.isPending} disabled={confirm.trim() !== d.row.name.trim()} onClick={() => remove.mutate()}>
            {now ? "Delete now" : "Delete in 30 days"}
          </Button>
        </>
      }
    >
      <p className="text-body">
        The workspace closes now and everyone in it is signed out. After 30 days its {say("leads, emails", "profile, sources, companies, notes")}, mailboxes and settings are deleted for good; until then you can restore it. Members keep their
        accounts and can ask you for a new workspace.
      </p>
      <PagesNote kind={d.row.kind}>Their public pages stop answering now and are deleted with the rest. Restoring the customer in time puts them back online at once.</PagesNote>
      <Field label={`Type “${d.row.name}” to confirm`}>
        <Input value={confirm} onChange={(e) => setConfirm(e.target.value)} className="w-full" />
      </Field>
      <Checkbox checked={now} onChange={setNow} label="Delete everything now, without the 30 days to restore it" />
      <Note value={note} onChange={setNote} />
      <Problem error={remove.error} />
    </Dialog>
  );
}

function RequestBanner({ d, onChange }: { d: Detail; onChange: () => void }) {
  const dismiss = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/dismiss-request", { params: { path: { workspace_id: d.row.id } } })),
    onSuccess: onChange,
  });
  const latest = d.requests[0]!;
  return (
    <Callout tone="attention" title="They asked for more AI credits" className="mb-4">
      <span>
        {latest.data.amount ? <strong>{wholeCredits(Number(latest.data.amount))}</strong> : latest.data.step ? <strong>{stepName(String(latest.data.step))}</strong> : "No amount named"}
        {latest.note ? `: “${latest.note}”` : ""} · <When iso={latest.at} time />
      </span>
      <div className="mt-2">
        <Button size="sm" variant="secondary" busy={dismiss.isPending} onClick={() => dismiss.mutate()}>
          Dismiss without granting
        </Button>
      </div>
    </Callout>
  );
}

// ------------------------------------------------------------------ dialogs

/** What an action does to a job seeker's public pages. A seller has none. */
const PagesNote = ({ kind, children }: { kind?: Kind; children: ReactNode }) =>
  kind === "job_seeker" ? <Callout tone="info">{children}</Callout> : null;

/** Staff take one page offline by its link, without opening the workspace. */
function TakeDownDialog({ d, onClose }: { d: Detail; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [address, setAddress] = useState("");
  const takeDown = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/pages/withdraw", { params: { path: { workspace_id: d.row.id } }, body: { address: address.trim() } })),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["admin"] }),
  });
  return (
    <Dialog
      title={`Take down a public page · ${d.row.name}`}
      tone="danger"
      onClose={onClose}
      footer={
        takeDown.isSuccess ? (
          <Button autoFocus onClick={onClose}>
            Done
          </Button>
        ) : (
          <>
            <Button variant="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button variant="danger" busy={takeDown.isPending} disabled={!address.trim()} onClick={() => takeDown.mutate()}>
              Take it down
            </Button>
          </>
        )
      }
    >
      {takeDown.isSuccess ? (
        <p role="status" className="text-body">
          {takeDown.data.company_name ? <>The page for <strong>{takeDown.data.company_name}</strong></> : "That page"} is down. Its link no longer opens.
        </p>
      ) : (
        <>
          <Field label="Link to the page" hint="Paste the whole address, as it was sent.">
            <Input type="url" value={address} onChange={(e) => setAddress(e.target.value)} autoFocus className="w-full" />
          </Field>
          <p className="text-body">Only this page goes down, at once. It is recorded in the audit log.</p>
          <Problem error={takeDown.error} />
        </>
      )}
      <p className="text-small text-muted">They can publish a new one. To stop that, suspend the customer.</p>
    </Dialog>
  );
}

function Note({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <Field label="Note" hint="Optional. Kept in the audit log.">
      <Textarea rows={2} value={value} onChange={(e) => onChange(e.target.value)} className="w-full" />
    </Field>
  );
}

function GrantDialog({ d, onClose, onDone }: { d: Detail; onClose: () => void; onDone: () => void }) {
  const [amount, setAmount] = useState(500);
  const [expiry, setExpiry] = useState<"period" | "date" | "never">("period");
  const [date, setDate] = useState("");
  const [note, setNote] = useState("");
  const [resume, setResume] = useState(true);
  const say = sayFor(d.row.kind);
  const waiting = d.row.waiting;
  const remaining = d.row.credits.remaining_milli;
  const expires = expiry === "period" ? d.row.period_end : expiry === "date" && date ? new Date(`${date}T23:59:59`).toISOString() : null;
  const grant = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/grants", { params: { path: { workspace_id: d.row.id } }, body: { amount, expires_at: expires, note, resume_now: resume } })),
  });
  return (
    <Dialog
      title={`Grant AI credits · ${d.row.name}`}
      onClose={() => {
        if (grant.isSuccess) onDone();
        else onClose();
      }}
      footer={
        grant.isSuccess ? (
          <Button onClick={onDone}>Done</Button>
        ) : (
          <>
            <Button variant="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button busy={grant.isPending} disabled={amount < 1 || (expiry === "date" && !date)} onClick={() => grant.mutate()}>
              Grant {wholeCredits(amount)}
            </Button>
          </>
        )
      }
    >
      {grant.isSuccess ? (
        <p role="status" className="text-body">
          Granted {wholeCredits(amount)}.{" "}
          {grant.data.resumed_leads + grant.data.resumed_rows > 0 ? `${grant.data.resumed_rows} waiting added as ${say("leads", "companies")} and ${grant.data.resumed_leads} ${say("lead(s)", "companies")} set going.` : "Nothing was waiting."}
        </p>
      ) : (
        <>
          <Field label="AI credits" hint="Added to each month's allowance while the grant lasts.">
            <Input type="number" min={1} step="100" value={amount} onChange={(e) => setAmount(Math.max(0, Math.round(Number(e.target.value))))} className="w-40" />
          </Field>
          <fieldset className="space-y-1 text-body">
            <legend className="mb-1 text-small font-medium">Expires</legend>
            {(
              [
                ["period", `End of this period (${new Date(d.row.period_end).toLocaleDateString()})`],
                ["date", "On a date"],
                ["never", "Never"],
              ] as const
            ).map(([value, label]) => (
              <label key={value} className="flex items-center gap-2">
                <input type="radio" name="expiry" checked={expiry === value} onChange={() => setExpiry(value)} className="accent-[var(--primary)]" />
                {label}
                {value === "date" && expiry === "date" && <Input type="date" aria-label="Expiry date" value={date} onChange={(e) => setDate(e.target.value)} className="ml-1 w-40" />}
              </label>
            ))}
          </fieldset>
          <Note value={note} onChange={setNote} />
          <Checkbox label={`Set waiting work going now${waiting ? ` (${waiting} waiting)` : ""}`} checked={resume} onChange={setResume} />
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
    mutationFn: () =>
      ok(client.POST("/api/admin/customers/{workspace_id}/access", { params: { path: { workspace_id: d.row.id } }, body: days === "date" ? { until: preview?.toISOString(), note } : { days, note } })),
    onSuccess: onDone,
  });
  return (
    <Dialog
      title={`Extend access · ${d.row.name}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={extend.isPending} disabled={!preview} onClick={() => extend.mutate()}>
            Extend
          </Button>
        </>
      }
    >
      {d.row.access === "read_only" && <Callout tone="attention">Access has ended, so the workspace is read-only. Extending reopens it at once and the worker continues where it stopped.</Callout>}
      <Field label="Add">
        <Select value={String(days)} onChange={(e) => setDays(e.target.value === "date" ? "date" : Number(e.target.value))}>
          <option value="7">7 days</option>
          <option value="14">14 days</option>
          <option value="30">30 days</option>
          <option value="90">90 days</option>
          <option value="date">Until a date…</option>
        </Select>
      </Field>
      {days === "date" && (
        <Field label="Until">
          <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} className="w-full" />
        </Field>
      )}
      {preview && <p className="text-body">New end: <strong>{preview.toLocaleDateString(undefined, { day: "numeric", month: "long", year: "numeric" })}</strong></p>}
      <Note value={note} onChange={setNote} />
      <Problem error={extend.error} />
    </Dialog>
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
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={change.isPending} disabled={plan === d.row.plan_code} onClick={() => change.mutate()}>
            Change plan
          </Button>
        </>
      }
    >
      <Field label="Plan">
        <Select value={plan} onChange={(e) => setPlan(e.target.value)}>
          {plans.data?.plans.map((p) => (
            <option key={p.code} value={p.code}>
              {p.name}
            </option>
          ))}
          <option value="unlimited">Unlimited</option>
        </Select>
      </Field>
      {chosen && (
        <p className="text-small text-muted">
          {chosen.name}: {wholeCredits(chosen.monthly_credits)} a month; {chosen.seats ?? "any number of"} people, {chosen.mailboxes ?? "any number of"} mailboxes. Their own overrides and grants stay.
        </p>
      )}
      <Note value={note} onChange={setNote} />
      <Problem error={change.error} />
    </Dialog>
  );
}

function EngineDialog({ d, onClose, onDone }: { d: Detail; onClose: () => void; onDone: () => void }) {
  const [note, setNote] = useState("");
  const starting = Boolean(d.row.engine_stop);
  const change = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/engine", { params: { path: { workspace_id: d.row.id } }, body: { running: starting, note } })),
    onSuccess: onDone,
  });
  return (
    <Dialog
      title={`${starting ? "Start" : "Stop"} automatic work · ${d.row.name}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={change.isPending} onClick={() => change.mutate()}>
            Confirm
          </Button>
        </>
      }
    >
      <p className="text-body">
        {starting
          ? "The engine does their work by itself again: research, writing, retries and discovery."
          : "Nothing moves by itself: no research, writing, retries or discovery. Runs they start still run, and their mailboxes are still looked after. Their admins cannot start it again; only staff can."}
      </p>
      {!starting && <PagesNote kind={d.row.kind}>Their public pages stay online.</PagesNote>}
      <Note value={note} onChange={setNote} />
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
      title={`Stop while Review holds · ${d.row.name}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={change.isPending} disabled={!valid || value === d.row.review_limit} onClick={() => change.mutate()}>
            Save
          </Button>
        </>
      }
    >
      <Field label="Stop while Review holds" hint={`No automatic search while this many ${sayFor(d.row.kind)("drafts", "notes")} wait for them; it resumes below. 1 to 500.`}>
        <Input type="number" min={1} max={500} value={limit} onChange={(e) => setLimit(e.target.value)} className="w-full" />
      </Field>
      <p className="mt-2 text-small text-muted">This is the same setting their admins see under Settings, Limits and budget. They may change it again.</p>
      <Note value={note} onChange={setNote} />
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
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={change.isPending} disabled={choice === (d.row.country_rules ?? "platform")} onClick={() => change.mutate()}>
            Save
          </Button>
        </>
      }
    >
      <Field label="Country rules for this customer">
        <Select value={choice} onChange={(e) => setChoice(e.target.value as typeof choice)} className="w-full">
          <option value="platform">Same as every customer{everyone}</option>
          <option value="off">Off</option>
          <option value="on">On</option>
        </Select>
      </Field>
      <p className="mt-2 text-small text-muted">
        {sayFor(d.row.kind)(
          "Off: no lead is held or blocked by its country. Leads already held go on when someone there presses Release on their Compliance page. On: leads are checked, and their admins may still switch the rules off.",
          "Off: no company is held or blocked by its country. Companies already held go on when someone there presses Release on their Compliance page. On: companies are checked, and their admins may still switch the rules off.",
        )}
      </p>
      {d.row.kind === "job_seeker" && choice === "on" && (
        <Callout tone="attention">Some countries' footers need a postal address. A job seeker's setup does not ask for one, so notes to those countries stop until they add it under Settings, Profile.</Callout>
      )}
      <Note value={note} onChange={setNote} />
      <Problem error={change.error} />
    </Dialog>
  );
}

function StatusDialog({ d, to, onClose, onDone }: { d: Detail; to: "active" | "paused" | "suspended"; onClose: () => void; onDone: () => void }) {
  const [note, setNote] = useState("");
  const change = useMutation({
    mutationFn: () => ok(client.PATCH("/api/admin/customers/{workspace_id}/status", { params: { path: { workspace_id: d.row.id } }, body: { status: to, note } })),
    onSuccess: onDone,
  });
  const effect = {
    paused: "Nothing runs for them, not even a run they start (no research, no drafts). They can still sign in and read everything. To stop only the automatic work, use Stop automatic work.",
    suspended: "Nobody in it can use the workspace, and everyone is signed out now. Nothing is deleted.",
    active: "The engine runs again and people can work normally.",
  }[to];
  const pages = {
    paused: "Their public pages go offline too: a link already sent shows “not found” until you make the customer active again.",
    suspended: "Their public pages go offline now. They come back when you make the customer active again, so take down a bad page first.",
    active: "Their published pages are online again, at the same links.",
  }[to];
  return (
    <Dialog
      title={`${to === "active" ? "Make active" : to === "paused" ? "Pause all runs" : "Suspend"} · ${d.row.name}`}
      tone={to === "suspended" ? "danger" : undefined}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button variant={to === "suspended" ? "danger" : "primary"} busy={change.isPending} onClick={() => change.mutate()}>
            Confirm
          </Button>
        </>
      }
    >
      <p className="text-body">{effect}</p>
      <PagesNote kind={d.row.kind}>{pages}</PagesNote>
      <Note value={note} onChange={setNote} />
      <Problem error={change.error} />
    </Dialog>
  );
}

// ------------------------------------------------------------------ tabs

const Meters = ({ d }: { d: Detail }) => (
  <div className="flex items-center justify-between gap-3 text-body">
    <span>AI credits</span>
    <UseBar used={Math.round(d.row.credits.used_milli / 1000)} total={d.row.credits.allowance} />
  </div>
);

function Overview({ d, onChange }: { d: Detail; onChange: () => void }) {
  const say = sayFor(d.row.kind);
  const resume = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers/{workspace_id}/resume", { params: { path: { workspace_id: d.row.id } } })),
    onSuccess: onChange,
  });
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <GettingStarted d={d} />
      <Card title="This period" subtitle={`Renews ${new Date(d.row.period_end).toLocaleDateString()}`}>
        <Meters d={d} />
      </Card>
      <Card title="Waiting work" subtitle="Stopped only because the AI credits ran out. It continues by itself when credits are back.">
        {d.row.waiting === 0 ? (
          <p className="text-body text-muted">Nothing is waiting.</p>
        ) : (
          <div className="flex items-center justify-between gap-3 text-body">
            <span>{d.row.waiting} {say("lead(s)", d.row.waiting === 1 ? "company" : "companies")} waiting</span>
            <Button size="sm" busy={resume.isPending} onClick={() => resume.mutate()}>
              Resume all now
            </Button>
          </div>
        )}
        <Problem error={resume.error instanceof ApiProblem && resume.error.code === "no_credits" ? new Error(`${resume.error.message}`) : resume.error} className="mt-2" />
      </Card>
      <Card title="Totals">
        <dl className="space-y-1.5 text-body">
          <Line label={wordsFor(d.row.kind).leads} value={d.row.leads} />
          <Line label="AI credits used this month" value={credits(d.row.credits_milli)} />
          <Line label="What it cost the platform" value={usd(d.row.cost_micro_usd)} />
          <Line label="Last active" value={d.row.last_active ? new Date(d.row.last_active).toLocaleString() : "never"} />
          <Line label="On this plan since" value={d.plan_started_at ? new Date(d.plan_started_at).toLocaleDateString() : "—"} />
        </dl>
      </Card>
    </div>
  );
}

type Progress = Schemas["CustomerProgressOut"];
type Stage = Progress["stage"];

/** The playbook's messages (docs/CUSTOMER_PLAYBOOK.md): the same words and {placeholders}. */
type Messages = Record<Stage, [string, string]>;
const SELLER_MESSAGES: Messages = {
  day0: ["Day 0", "Hi, welcome to Outbound! Your workspace is ready: {app_link}. So far we have found {companies} companies that may fit and made {leads} leads. I will check in tomorrow with how it is going."],
  day1: ["Day 1", "Hi, a quick update from Outbound: {leads} leads so far, and {in_review} emails are waiting for you in Emails ready. Today shows the best ones first: {app_link}"],
  day3: ["Day 3", "Hi, one tip for Outbound: approve your first five emails in Emails ready ({app_link}/review). Each one you approve is saved as a draft in your mailbox, and you send it yourself. {approved} approved so far."],
  day5: ["Day 5: offer a call", "Hi, how is Outbound going for you? {approved} emails approved and {in_review} waiting so far. Would a 15-minute call help? Tell me a time that suits you and I will walk you through it."],
};
const SEEKER_MESSAGES: Messages = {
  day0: ["Day 0", "Hi, welcome to Outbound! Your workspace is ready: {app_link}. Start with two of these: résumé, website, LinkedIn, GitHub. Then check your profile and say what you want under Job search. I will check in tomorrow with how it is going."],
  day1: ["Day 1", "Hi, a quick update from Outbound. Companies so far: {leads}; notes waiting for you in Notes ready: {in_review}. Today shows what to do next: {app_link}"],
  day3: ["Day 3", "Hi, one tip for Outbound: read your first notes in Notes ready ({app_link}/review), each with its page beside it. Approving a note saves it as a draft in your mailbox and makes its page public; you send the note yourself. {approved} approved so far."],
  day5: ["Day 5: offer a call", "Hi, how is your job search going with Outbound? Notes approved so far: {approved}; waiting for you: {in_review}. Would a 15-minute call help? Tell me a time that suits you and I will walk you through it."],
};
const messagesFor = (kind?: Kind) => sayFor(kind)(SELLER_MESSAGES, SEEKER_MESSAGES);

function fillMessage(template: string, p: Progress, origin: string): string {
  const values: Record<string, string> = {
    app_link: `${origin}/w/${p.slug}`,
    companies: String(p.candidates),
    leads: String(p.leads),
    in_review: String(p.in_review),
    approved: String(p.approved),
  };
  return template.replace(/\{(\w+)\}/g, (all, key: string) => values[key] ?? all);
}

function GettingStarted({ d }: { d: Detail }) {
  const progress = useQuery({
    queryKey: ["admin", "customer", d.row.id, "progress"],
    queryFn: () => ok(client.GET("/api/admin/customers/{workspace_id}/progress", { params: { path: { workspace_id: d.row.id } } })),
  });
  const [chosen, setChosen] = useState<Stage | null>(null);
  const [copied, setCopied] = useState(false);
  const p = progress.data;
  const seeker = d.row.kind === "job_seeker";
  const say = sayFor(d.row.kind);
  const words = wordsFor(d.row.kind);
  const messages = messagesFor(d.row.kind);
  // The one-line summary stays visible when the card is closed (Stitch: "Staff Admin: Customer Overview (Getting Started)").
  const summary = p
    ? `${messages[p.stage][0]} · ${p.setup_done} of ${p.setup_total} setup steps · ${p.candidates} companies found`
    : "How they are getting on";
  return (
    <Card className="lg:col-span-2" title="Getting started" subtitle={summary} collapsible defaultOpen>
      <QueryState query={progress} rows={4}>
        {(p) => {
          const stage = chosen ?? p.stage;
          const text = fillMessage(messages[stage][1], p, window.location.origin);
          return (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <Stat label="Setup steps done" value={`${p.setup_done}/${p.setup_total}`} />
                {seeker && (
                  <div className="grid lg:col-span-3">
                    <Stat label="Next step" value={<span className="text-body">{p.next_step ?? "Setup is done"}</span>} />
                  </div>
                )}
                <Stat
                  label="First run"
                  value={<span className="text-body">{p.first_run_at ? ago(p.first_run_at) : "Not yet"}</span>}
                  hint={p.first_run_status ?? undefined}
                />
                <Stat label="Companies found" value={p.candidates} />
                <Stat label={words.leads} value={p.leads} />
                <Stat label={`Waiting in ${words.review}`} value={p.in_review} tone={p.in_review > 0 ? "primary" : undefined} />
                <Stat label={say("Emails approved", "Notes approved")} value={p.approved} />
                {seeker && <Stat label="Pages live" value={p.pages_live ?? 0} />}
                <Stat label="Last active" value={<span className="text-body">{p.last_active ? ago(p.last_active) : "Never"}</span>} />
                <Stat label="AI credits left" value={p.credits_remaining_milli == null ? "No limit" : credits(p.credits_remaining_milli)} />
              </div>
              <div className="space-y-3 rounded-xl border border-line p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-small font-medium">Check-in message</p>
                  <Segmented
                    label="Which message"
                    value={stage}
                    options={(Object.keys(messages) as Stage[]).map((s) => [s, messages[s][0]] as const)}
                    onChange={(s) => {
                      setChosen(s);
                      setCopied(false);
                    }}
                  />
                </div>
                <Textarea readOnly rows={4} value={text} aria-label="Message to send" className="w-full" />
                <div className="flex flex-wrap items-center justify-end gap-2">
                  <span role="status" className="text-small text-muted">
                    {copied ? "Copied. Send it yourself on WhatsApp." : "Only to customers who agreed to be messaged there."}
                  </span>
                  <Button
                    size="sm"
                    onClick={() => {
                      // Say "Copied" only when it was: the browser may refuse, and the text can be selected.
                      navigator.clipboard?.writeText(text).then(() => setCopied(true), () => setCopied(false));
                    }}
                  >
                    Copy message
                  </Button>
                </div>
              </div>
            </div>
          );
        }}
      </QueryState>
    </Card>
  );
}

const Line = ({ label, value }: { label: string; value: ReactNode }) => (
  <div className="flex justify-between gap-3">
    <dt className="text-muted">{label}</dt>
    <dd className="font-medium">{value}</dd>
  </div>
);

function Limits({ d, onChange }: { d: Detail; onChange: () => void }) {
  const [edit, setEdit] = useState<string | null>(null);
  const revoke = useMutation({
    mutationFn: (v: { kind: "grant" | "override"; id: string }) =>
      v.kind === "grant"
        ? ok(client.DELETE("/api/admin/customers/{workspace_id}/grants/{grant_id}", { params: { path: { workspace_id: d.row.id, grant_id: v.id } } }))
        : ok(client.DELETE("/api/admin/customers/{workspace_id}/overrides/{override_id}", { params: { path: { workspace_id: d.row.id, override_id: v.id } } })),
    onSuccess: onChange,
  });
  const live = d.overrides.filter((o) => !o.revoked_at);
  return (
    <div className="space-y-4">
      <Card tour="admin-limits" title="AI credits" subtitle={`Period ${new Date(d.row.period_start).toLocaleDateString()} to ${new Date(d.row.period_end).toLocaleDateString()}`}>
        <Table>
          <thead>
            <tr>
              <Th>Plan, a month</Th>
              <Th>Override</Th>
              <Th>Grants</Th>
              <Th>Used</Th>
              <Th>Left</Th>
              <Th />
            </tr>
          </thead>
          <tbody>
            <tr>
              <Td>{wholeCredits(d.row.credits.plan_monthly)}</Td>
              <Td>{d.row.credits.monthly !== d.row.credits.plan_monthly ? wholeCredits(d.row.credits.monthly) : "—"}</Td>
              <Td>{d.row.credits.granted ? `+${wholeCredits(d.row.credits.granted)}` : "—"}</Td>
              <Td>{credits(d.row.credits.used_milli)}</Td>
              <Td className={d.row.credits.remaining_milli === 0 ? "font-semibold text-error" : ""}>{d.row.credits.remaining_milli == null ? "No limit" : credits(d.row.credits.remaining_milli)}</Td>
              <Td className="text-right">
                <Button size="sm" variant="ghost" onClick={() => setEdit("monthly_credits")}>
                  Change monthly
                </Button>
              </Td>
            </tr>
          </tbody>
        </Table>
      </Card>
      <Card title="History" subtitle="Every override and grant. Withdrawing one keeps its record.">
        <Problem error={revoke.error} className="mb-2" />
        <ul className="divide-y divide-line text-body">
          {[
            ...d.grants.map((g) => ({ at: g.created_at, id: g.id, kind: "grant" as const, dead: g.revoked_at, text: `+${wholeCredits(g.amount)}${g.step ? ` (was ${stepName(g.step).toLowerCase()})` : ""}`, extra: g.expires_at ? `expires ${new Date(g.expires_at).toLocaleDateString()}` : "never expires", note: g.note })),
            ...d.overrides.map((o) => ({ at: o.created_at, id: o.id, kind: "override" as const, dead: o.revoked_at, text: `${o.key.replace("limit.", "old step limit: ").replace("feature.", "feature: ")} → ${o.value === null ? "unlimited" : String(o.value)}`, extra: o.expires_at ? `until ${new Date(o.expires_at).toLocaleDateString()}` : "no end", note: o.note })),
          ]
            .sort((a, b) => b.at.localeCompare(a.at))
            .map((item) => (
              <li key={`${item.kind}-${item.id}`} className={`flex flex-wrap items-center justify-between gap-2 py-2 ${item.dead ? "text-muted line-through" : ""}`}>
                <span>
                  <strong className="font-medium">{item.text}</strong> · <When iso={item.at} /> · {item.extra}
                  {item.note && <> · “{item.note}”</>}
                </span>
                {!item.dead && (
                  <Button size="sm" variant="danger-ghost" busy={revoke.isPending && revoke.variables?.id === item.id} onClick={() => revoke.mutate({ kind: item.kind, id: item.id })}>
                    {item.kind === "grant" ? "Revoke" : "Undo"}
                  </Button>
                )}
              </li>
            ))}
          {d.grants.length + d.overrides.length === 0 && <li className="py-2 text-muted">Nothing yet.</li>}
        </ul>
      </Card>
      {live.length > 0 && <p className="text-small text-muted">{live.length} active override(s) apply on top of the plan.</p>}
      {edit && <OverrideDialog d={d} keyName={edit} onClose={() => setEdit(null)} onDone={() => { setEdit(null); onChange(); }} />}
    </div>
  );
}

const OVERRIDE_LABELS: Record<string, string> = {
  monthly_credits: "AI credits a month",
  seats: "People (seats)",
  mailboxes: "Mailboxes",
  active_campaigns: "Active campaigns",
  max_leads_per_run: "Leads per run",
  max_prospect_budget: "Most they may set as budget per lead (AI credits)",
};
const SEEKER_OVERRIDE_LABELS: Record<string, string> = {
  ...OVERRIDE_LABELS,
  active_campaigns: "Active job searches",
  max_leads_per_run: "Companies per run",
  max_prospect_budget: "Most they may set as budget per company (AI credits)",
};
const overrideLabel = (key: string, kind?: Kind) => sayFor(kind)(OVERRIDE_LABELS, SEEKER_OVERRIDE_LABELS)[key] ?? key;

function OverrideDialog({ d, keyName, onClose, onDone }: { d: Detail; keyName: string; onClose: () => void; onDone: () => void }) {
  const label = overrideLabel(keyName, d.row.kind);
  const current = { monthly_credits: d.row.credits.monthly, seats: d.row.seats, mailboxes: d.row.mailbox_limit, active_campaigns: d.row.active_campaigns, max_leads_per_run: d.row.max_leads_per_run, max_prospect_budget: d.row.max_prospect_budget_credits }[keyName];
  const [unlimited, setUnlimited] = useState(current === null);
  const [value, setValue] = useState(current ?? 0);
  const [until, setUntil] = useState("");
  const [note, setNote] = useState("");
  const save = useMutation({
    mutationFn: () => ok(client.PUT("/api/admin/customers/{workspace_id}/overrides", { params: { path: { workspace_id: d.row.id } }, body: { key: keyName, value: unlimited ? null : value, expires_at: until ? new Date(`${until}T23:59:59`).toISOString() : null, note } })),
    onSuccess: onDone,
  });
  return (
    <Dialog
      title={`${label} · ${d.row.name}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={save.isPending} onClick={() => save.mutate()}>
            Set
          </Button>
        </>
      }
    >
      <p className="text-small text-muted">Now: {current ?? "unlimited"}. This replaces the plan's value for this customer only.</p>
      <Checkbox label="No limit" checked={unlimited} onChange={setUnlimited} />
      {!unlimited && (
        <Field label="New limit">
          <Input type="number" min={0} value={value} onChange={(e) => setValue(Math.max(0, Number(e.target.value)))} className="w-full" />
        </Field>
      )}
      <Field label="Until" hint="Optional. Empty: no end.">
        <Input type="date" value={until} onChange={(e) => setUntil(e.target.value)} className="w-full" />
      </Field>
      <Note value={note} onChange={setNote} />
      <Problem error={save.error} />
    </Dialog>
  );
}

const FEATURES: [string, string, string][] = [
  ["directory_bypass", "Can skip the lead directory", "May search vendors directly instead of the shared verified directory."],
  ["discovery", "Can find companies by search", "Discovery from an ideal-customer description."],
  ["follow_ups", "Follow-ups", "Later follow-up emails (not built yet)."],
  ["auto_send", "Automatic sending", "Later sending without a person pressing Send (not built yet)."],
];
const SEEKER_WHY: Record<string, string> = { discovery: "Discovery from what they want in Job search.", follow_ups: "Later follow-up notes (not built yet)." };

function Access({ d, onChange }: { d: Detail; onChange: () => void }) {
  const [edit, setEdit] = useState<string | null>(null);
  const toggle = useMutation({
    mutationFn: (v: { feature: string; on: boolean }) => ok(client.PUT("/api/admin/customers/{workspace_id}/overrides", { params: { path: { workspace_id: d.row.id } }, body: { key: `feature.${v.feature}`, value: v.on, note: "set in the console" } })),
    onSuccess: onChange,
  });
  const numbers: [string, number | null][] = [
    ["seats", d.row.seats],
    ["mailboxes", d.row.mailbox_limit],
    ["active_campaigns", d.row.active_campaigns],
    ["max_leads_per_run", d.row.max_leads_per_run],
    ["max_prospect_budget", d.row.max_prospect_budget_credits],
  ];
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card title="Status">
        <div className="space-y-2 text-body">
          <div>
            <AccessPill row={d.row} /> <span className="ml-2 text-muted">{d.row.status}</span>
          </div>
          <p className="text-small text-muted">Pause, suspend or reopen from the More menu above.</p>
        </div>
      </Card>
      <Card title="Features" subtitle="Switch a capability on or off for this customer.">
        <ul className="space-y-3">
          {FEATURES.map(([key, label, why]) => (
            <li key={key}>
              <Checkbox label={label} hint={(d.row.kind === "job_seeker" && SEEKER_WHY[key]) || why} checked={d.row.features.includes(key)} disabled={toggle.isPending} onChange={(on) => toggle.mutate({ feature: key, on })} />
            </li>
          ))}
        </ul>
        <Problem error={toggle.error} className="mt-2" />
      </Card>
      <Card title="Allowances" subtitle="From the plan, unless changed for this customer." className="lg:col-span-2">
        <Table>
          <tbody>
            {numbers.map(([key, value]) => (
              <tr key={key}>
                <Td className="font-medium">{overrideLabel(key, d.row.kind)}</Td>
                <Td>{value ?? "No limit"}</Td>
                <Td className="text-right">
                  <Button size="sm" variant="ghost" onClick={() => setEdit(key)}>
                    Edit
                  </Button>
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
      </Card>
      {edit && <OverrideDialog d={d} keyName={edit} onClose={() => setEdit(null)} onDone={() => { setEdit(null); onChange(); }} />}
    </div>
  );
}

function Members({ d, onChange }: { d: Detail; onChange: () => void }) {
  const base = { workspace_id: d.row.id };
  const [removing, setRemoving] = useState<{ id: string; label: string } | null>(null);
  const role = useMutation({
    mutationFn: async (v: { id: string; role: "admin" | "member" }) => {
      const r = await client.PATCH("/api/admin/customers/{workspace_id}/members/{user_id}", { params: { path: { ...base, user_id: v.id } }, body: { role: v.role } });
      if (!r.response.ok) throw new Error("That change was refused: a workspace keeps at least one admin.");
    },
    onSuccess: onChange,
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
    <Card title="Members" subtitle="Who can sign in to this workspace. Changes here are recorded in the audit log.">
      <Problem error={role.error} className="mb-2" />
      <Table>
        <thead>
          <tr>
            <Th>Person</Th>
            <Th>Role</Th>
            <Th>Last signed in</Th>
            <Th />
          </tr>
        </thead>
        <tbody>
          {d.members.map((m) => (
            <tr key={m.user_id}>
              <Td>
                <span className="font-medium">{m.name || m.email}</span>
                {m.name && <span className="block text-label text-muted">{m.email}</span>}
              </Td>
              <Td>
                <Select aria-label={`Role of ${m.email}`} value={m.role} onChange={(e) => role.mutate({ id: m.user_id, role: e.target.value as "admin" | "member" })}>
                  <option value="admin">Admin</option>
                  <option value="member">Member</option>
                </Select>
              </Td>
              <Td className="text-muted">{m.last_login_at ? new Date(m.last_login_at).toLocaleString() : "Never"}</Td>
              <Td className="text-right">
                <Button size="sm" variant="danger-ghost" onClick={() => setRemoving({ id: m.user_id, label: m.email })}>
                  Remove
                </Button>
              </Td>
            </tr>
          ))}
        </tbody>
      </Table>
      {removing && (
        <Confirm title={`Remove ${removing.label}?`} confirmLabel="Remove" busy={remove.isPending} error={remove.error} onClose={() => setRemoving(null)} onConfirm={() => remove.mutate(removing.id)}>
          They lose access to this workspace at once. Their {sayFor(d.row.kind)("leads", "companies")} and work stay.
        </Confirm>
      )}
    </Card>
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
    <Card title="Mailboxes" subtitle="Addresses and health only; the customer connects and manages them.">
      {d.mailboxes.length === 0 ? (
        <p className="text-body text-muted">None connected.</p>
      ) : (
        <Table>
          <thead>
            <tr>
              <Th>Address</Th>
              <Th>Type</Th>
              <Th>Status</Th>
              <Th>DNS</Th>
              <Th>Last checked</Th>
              <Th />
            </tr>
          </thead>
          <tbody>
            {d.mailboxes.map((m) => (
              <tr key={m.id}>
                <Td className="font-mono text-small">{m.address}</Td>
                <Td>{m.gateway}</Td>
                <Td>{m.status === "active" ? <Pill tone="good">working</Pill> : <Pill tone="error">{m.status.replace("_", " ")}</Pill>}</Td>
                <Td>{m.dns_ok === null ? "not checked" : m.dns_ok ? "ok" : "problems"}</Td>
                <Td className="text-muted">{m.last_checked_at ? new Date(m.last_checked_at).toLocaleString() : "—"}</Td>
                <Td className="text-right">
                  {m.status !== "needs_reconnect" && (
                    <Button size="sm" variant="ghost" onClick={() => setAsking({ id: m.id, address: m.address })}>
                      Force reconnect
                    </Button>
                  )}
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
      {asking && (
        <Confirm title={`Make ${asking.address} reconnect?`} confirmLabel="Force reconnect" busy={reconnect.isPending} error={reconnect.error} onClose={() => setAsking(null)} onConfirm={() => reconnect.mutate(asking.id)}>
          Nothing is saved through this mailbox until the customer signs in to it again. Use it when a token may have leaked.
        </Confirm>
      )}
    </Card>
  );
}

function Activity({ d }: { d: Detail }) {
  return (
    <Card title="Activity" subtitle="Admin actions on this customer and its key events.">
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
    </Card>
  );
}
