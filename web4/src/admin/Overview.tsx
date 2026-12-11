import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Power, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { ago, credits, usd, wholeCredits } from "../lib/format";
import { DICTIONARY } from "../mode/dictionary";
import { Button, Empty, PageHeader } from "../ui/core";
import { ChipToggle, Field, Input, Select } from "../ui/form";
import { ConfirmDialog } from "../ui/overlay";
import { A, useGo, useParam } from "./nav";
import { Gate, KindBadge, KindOptions, Pill, PlanBadge, Problem, Section, Stat, Table, Td, Th, TypedConfirm, When, healthOf, type Kind } from "./kit";
import { poll } from "../lib/poll";

/** How long, as people say it. */
const wait = (seconds: number) => (seconds < 60 ? "under a minute" : seconds < 3600 ? `${Math.round(seconds / 60)} min` : `${Math.floor(seconds / 3600)} h ${Math.round((seconds % 3600) / 60)} min`);
const ATTENTION = { credit_request: "Asked for more credits", access_ending: "Access ending", mailbox: "Mailbox needs reconnecting", deletion_due: "Waiting to be deleted", workspace_request: "New workspace" } as const;

export function OverviewPage() {
  const overview = useQuery({ queryKey: ["admin", "overview"], queryFn: () => ok(client.GET("/api/admin/overview")), ...poll.lists });
  const customers = useQuery({ queryKey: ["admin", "customers", "overview"], queryFn: () => ok(client.GET("/api/admin/customers", { params: { query: {} } })), ...poll.lists });
  const requests = useQuery({ queryKey: ["admin", "workspace-requests"], queryFn: () => ok(client.GET("/api/admin/workspace-requests")), ...poll.lists });
  const updated = overview.dataUpdatedAt ? new Date(overview.dataUpdatedAt).toISOString() : null;
  return (
    <>
      <PageHeader title="Overview" actions={updated && <span className="text-small text-muted">Updated {ago(updated)}</span>} />
      <Gate query={overview} rows={6}>
        {(o) => {
          const attention = o.attention.filter((a) => a.kind !== "workspace_request");
          const waiting = attention.length + (requests.data?.length ?? 0);
          return (
            <div className="space-y-6">
              <Section title="Needs attention">
                {attention.length === 0 ? (
                  <p className="text-body text-muted">Nothing needs you. Credit requests, access that is about to end and mailbox problems show here.</p>
                ) : (
                  <ul className="divide-y divide-line">
                    {attention.map((a, i) => (
                      <li key={i} className="flex items-center justify-between gap-3 py-2.5">
                        <span className="min-w-0">
                          <strong className="font-semibold">{a.workspace_name}</strong>
                          <span className="block text-small text-muted">
                            {ATTENTION[a.kind]}: {a.detail}
                          </span>
                        </span>
                        <A to="/customers/$id" params={{ id: a.workspace_id }} className="inline-flex min-h-8 shrink-0 items-center rounded-lg border border-line-strong px-3 text-small font-semibold hover:bg-surface-2">
                          Open
                        </A>
                      </li>
                    ))}
                  </ul>
                )}
              </Section>
              <EngineCard part="status" />
              <WorkerCard worker={o.worker} />
              <RequestsCard requests={requests.data ?? []} />
              <NoticeBoard />
              <div className="grid grid-cols-2 gap-3 xl:grid-cols-5">
                <Stat label="Active workspaces" value={o.customers} hint={`${DICTIONARY.job.name} ${o.job_seekers ?? 0} · ${DICTIONARY.customer.name} ${o.sellers ?? 0}${o.expiring ? ` · ${o.expiring} end within 7 days` : ""}`} tone={o.expiring ? "attention" : undefined} />
                {/* The server counts drafts made and credits used this month; it keeps no count of approvals today or of credits granted. */}
                <Stat label="Drafts made this month" value={o.drafts_made.toLocaleString()} hint={`${o.leads_added.toLocaleString()} leads added`} />
                <Stat label="Waiting on staff" value={waiting} hint={waiting ? "Requests, endings, mailboxes" : "Queue clear"} tone={waiting ? "attention" : undefined} />
                <Stat label="AI credits used this month" value={credits(o.credits_milli, false)} hint={`Platform cost ${usd(o.cost_micro_usd)} (vendor bills)`} />
                <Stat label="Waiting for credits" value={o.waiting.toLocaleString()} hint={o.waiting_customers === 1 ? "1 customer" : `${o.waiting_customers} customers`} tone={o.waiting ? "attention" : undefined} />
              </div>
              <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
                <WritingCard writing={o.writing} />
                <ByVendorCard credits={o.credits_by_provider} cost={o.cost_by_provider} />
              </div>
              <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
                <Gate query={customers} rows={4}>{(rows) => <WorkspacesTable rows={rows} />}</Gate>
                <div className="min-w-0 space-y-4">
                  <CapsCard />
                </div>
              </div>
              <Section title="Recent admin activity" actions={<A to="/audit" className="text-small font-semibold text-primary hover:underline">Audit log</A>}>
                {o.activity.length === 0 ? (
                  <p className="text-body text-muted">Nothing yet.</p>
                ) : (
                  <ul className="divide-y divide-line text-body">
                    {o.activity.map((a) => (
                      <li key={a.id} className="flex flex-wrap items-baseline gap-x-2 py-1.5">
                        <When iso={a.at} time />
                        <span className="font-medium">{a.action.replaceAll("_", " ")}</span>
                        {a.workspace && <span className="text-muted">· {a.workspace}</span>}
                        {a.note && <span className="text-muted">· “{a.note}”</span>}
                      </li>
                    ))}
                  </ul>
                )}
              </Section>
              <EngineCard part="danger" />
            </div>
          );
        }}
      </Gate>
    </>
  );
}

/** The one place the engine is named for everyone: its real state, and the global stop. */
function EngineCard({ part }: { part: "status" | "danger" }) {
  const queryClient = useQueryClient();
  const settings = useQuery({ queryKey: ["admin", "settings"], queryFn: () => ok(client.GET("/api/admin/settings")) });
  const [asking, setAsking] = useState<"stop" | "start" | null>(null);
  const change = useMutation({
    mutationFn: (kill: boolean) => ok(client.PATCH("/api/admin/settings", { body: { version: settings.data?.version ?? 0, kill_runs: kill } })),
    onSuccess: () => {
      setAsking(null);
      void queryClient.invalidateQueries({ queryKey: ["admin"] });
    },
  });
  const stopped = settings.data?.kill_runs ?? false;
  const dialogs = (
    <>
      {asking === "stop" && (
        <TypedConfirm title="Stop the engine for everyone" typed="Stop the engine for everyone" confirmLabel="Stop the engine" busy={change.isPending} error={change.error} onCancel={() => setAsking(null)} onConfirm={() => change.mutate(true)}>
          Every customer&rsquo;s research, email finding, writing and drafting stops at once. Leads are kept and continue when you start it again. To stop one customer only, suspend that customer on its page.
        </TypedConfirm>
      )}
      <ConfirmDialog open={asking === "start"} title="Start the engine for everyone?" confirmLabel="Start the engine" busy={change.isPending} onCancel={() => setAsking(null)} onConfirm={() => change.mutate(false)}>
        Work continues where it stopped for every customer whose own engine is on.
        <Problem error={change.error} className="mt-2" />
      </ConfirmDialog>
    </>
  );
  if (part === "danger") {
    return (
      <section aria-labelledby="danger-zone" className="rounded-card border border-error bg-surface p-5">
        <h2 id="danger-zone" className="text-heading font-semibold text-error">Danger zone</h2>
        {!settings.data ? (
          <p className="mt-2 text-body text-muted">{settings.isError ? "The engine state is not known right now." : "Checking the engine…"}</p>
        ) : stopped ? (
          <p className="mt-2 text-body text-muted">The engine is already stopped. Start it from the top of this page.</p>
        ) : (
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <Button variant="danger" onClick={() => setAsking("stop")}>
              <Power className="size-4" aria-hidden /> Stop the engine for everyone
            </Button>
            <span className="text-small text-muted">Asks you to type it to confirm</span>
          </div>
        )}
        {dialogs}
      </section>
    );
  }
  return (
    <section className="card p-5" aria-labelledby="engine">
      {settings.isError ? (
        <p className="text-body text-muted">The engine state is not known right now. Try again in a moment.</p>
      ) : !settings.data ? (
        <p className="text-body text-muted">Checking the engine…</p>
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap items-start gap-x-4 gap-y-2">
            <Pill tone={stopped ? "error" : "good"}>{stopped ? "Stopped" : "Running"}</Pill>
            <div className="min-w-0 flex-1">
              <h2 id="engine" className="text-heading font-semibold text-ink">
                {stopped ? "Engine: stopped for everyone" : "Engine: running for all workspaces"}
              </h2>
              <p className="mt-0.5 text-body text-ink-2">
                {stopped
                  ? "No research, email finding, writing or drafting runs. Customers can still sign in and read."
                  : "Research, email finding, writing and drafting run for every workspace whose own engine is on."}
              </p>
            </div>
          </div>
          {stopped && (
            <div>
              <Button variant="primary" onClick={() => setAsking("start")}>
                <Power className="size-4" aria-hidden /> Start the engine
              </Button>
            </div>
          )}
        </div>
      )}
      {dialogs}
    </section>
  );
}

type WsRow = Schemas["CustomerRowOut"];
/** Chips for the workspaces table: each says how many rows it would leave. */
const WS_CHIPS: { key: string; label: string; test: (r: WsRow) => boolean }[] = [
  { key: "problem", label: "Has a problem", test: (r) => healthOf(r).tone !== "good" },
  { key: "seeker", label: DICTIONARY.job.name, test: (r) => r.kind === "job_seeker" },
  { key: "seller", label: DICTIONARY.customer.name, test: (r) => r.kind === "seller" },
  { key: "free", label: "Free", test: (r) => r.plan_code === "free" },
  { key: "paid", label: "Paid plan", test: (r) => r.plan_code !== "free" },
];

function WorkspacesTable({ rows }: { rows: WsRow[] }) {
  const go = useGo();
  const [q, setQ] = useParam("ws_q");
  const [show, setShow] = useParam("ws_show");
  const [text, setText] = useState(q);
  useEffect(() => setText(q), [q]);
  useEffect(() => {
    if (text === q) return;
    const t = window.setTimeout(() => setQ(text), 300);
    return () => window.clearTimeout(t);
  }, [text]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLElement && (e.target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName));
      if (e.key === "/" && !typing && !e.metaKey && !e.ctrlKey) {
        e.preventDefault();
        document.querySelector<HTMLInputElement>("input[data-workspace-search]")?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const live = rows.filter((r) => r.status !== "deleted");
  const picked = show ? show.split(",").filter((k) => WS_CHIPS.some((f) => f.key === k)) : [];
  const toggle = (key: string) => setShow((picked.includes(key) ? picked.filter((k) => k !== key) : [...picked, key]).join(","));
  const needle = text.trim().toLowerCase();
  const base = live.filter((r) => !needle || `${r.name} ${r.slug}`.toLowerCase().includes(needle));
  const passes = (r: WsRow, keys: string[]) => keys.every((k) => WS_CHIPS.find((f) => f.key === k)!.test(r));
  const matched = base.filter((r) => passes(r, picked));
  const filtered = Boolean(needle || picked.length);
  const clear = () => {
    setText("");
    setQ("");
    setShow("");
  };
  // Problems first, then the most recently active; the filtered view is not capped at twelve.
  const sorted = [...matched].sort((a, b) => Number(healthOf(a).tone === "good") - Number(healthOf(b).tone === "good") || (b.last_active ?? "").localeCompare(a.last_active ?? ""));
  const ranked = filtered ? sorted : sorted.slice(0, 12);
  return (
    <section className="card min-w-0 overflow-hidden" aria-labelledby="workspaces">
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
        <h2 id="workspaces" className="text-heading font-semibold text-ink">
          Workspaces
        </h2>
        <span className="flex flex-wrap items-center gap-3 text-small text-muted">
          {live.length > 0 && <span className="tnum" role="status">Showing {ranked.length} of {filtered ? matched.length : live.length}</span>}
          <A to="/customers" className="font-semibold text-primary hover:underline">
            All customers
          </A>
        </span>
      </div>
      {live.length > 0 && (
        <div className="space-y-2 border-t border-line px-5 py-3">
          <div className="relative">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" aria-hidden />
            <Input
              data-workspace-search
              type="search"
              aria-label="Search workspaces"
              value={text}
              placeholder="Name or short name; Enter opens the only match"
              title="Press / to search from anywhere on the page"
              className="pr-9 pl-9"
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Escape") setText("");
                if (e.key === "Enter" && matched.length === 1) void go({ to: "/customers/$id", params: { id: matched[0]!.id } });
              }}
            />
            <kbd aria-hidden className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 rounded border border-line bg-surface-2 px-1.5 font-mono text-label text-muted">/</kbd>
          </div>
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Show only">
            {WS_CHIPS.map((f) => {
              const on = picked.includes(f.key);
              const count = base.filter((r) => passes(r, on ? picked : [...picked, f.key])).length;
              return (
                <ChipToggle key={f.key} picked={on} disabled={!on && count === 0} onToggle={() => toggle(f.key)}>
                  {f.label} <span className="tnum text-muted">{count}</span>
                </ChipToggle>
              );
            })}
            {filtered && <Button variant="tertiary" size="sm" onClick={clear}>Clear filters</Button>}
          </div>
        </div>
      )}
      {ranked.length === 0 ? (
        <div className="border-t border-line p-5">
          {live.length === 0 ? (
            <Empty title="No customers yet" action={<A to="/customers" className="font-semibold text-primary underline">Invite the first one</A>} />
          ) : (
            <Empty title="No workspace matches" action={<Button variant="secondary" onClick={clear}>Clear filters</Button>} />
          )}
        </div>
      ) : (
        <Table className="relative rounded-none border-x-0 border-b-0">
          <thead>
            <tr>
              <Th>Name</Th>
              <Th>Kind</Th>
              <Th>Plan</Th>
              <Th className="text-right">Credits left</Th>
              <Th>Last activity</Th>
              <Th>Health</Th>
              <Th>
                <span className="sr-only">Action</span>
              </Th>
            </tr>
          </thead>
          <tbody>
            {ranked.map((r) => {
              const health = healthOf(r);
              return (
                <tr key={r.id} className="hover:bg-surface-2">
                  <Td>
                    <A to="/customers/$id" params={{ id: r.id }} className="font-semibold hover:underline">{r.name}</A>
                    <span className="block font-mono text-label text-muted">{r.slug}</span>
                  </Td>
                  <Td>
                    <KindBadge kind={r.kind} />
                  </Td>
                  <Td><PlanBadge code={r.plan_code} name={r.plan_name} /></Td>
                  <Td className="tnum text-right">{r.credits.remaining_milli == null ? "No limit" : credits(r.credits.remaining_milli, false)}</Td>
                  <Td className="whitespace-nowrap text-muted">{r.last_active ? ago(r.last_active) : "Never"}</Td>
                  <Td>
                    <Pill tone={health.tone}>{health.word}</Pill>
                  </Td>
                  <Td className="text-right">
                    <A to="/customers/$id" params={{ id: r.id }} aria-label={`Open ${r.name}`} className="inline-flex min-h-8 items-center rounded-lg border border-line-strong px-3 text-small font-semibold hover:bg-surface-2">
                      Open
                    </A>
                  </Td>
                </tr>
              );
            })}
          </tbody>
        </Table>
      )}
    </section>
  );
}

/** Internal platform issues, newest first. The worker, vendor caps and the lists below have their own cards. */
function NoticeBoard() {
  const queryClient = useQueryClient();
  const board = useQuery({ queryKey: ["admin", "notice-board"], queryFn: () => ok(client.GET("/api/admin/notice-board")), ...poll.lists });
  const dismiss = useMutation({
    mutationFn: (id: string) => ok(client.POST("/api/admin/notice-board/{notice_id}/dismiss", { params: { path: { notice_id: id } } })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["admin", "notice-board"] }),
  });
  const notices = board.data ?? [];
  return (
    <Section title="Notice board" subtitle="Problems inside the platform. Worker and vendor limits are on their own cards." actions={notices.length > 0 && <Pill tone="attention">{notices.length}</Pill>}>
      {board.isError ? (
        <p className="text-body text-muted">Not known right now.</p>
      ) : notices.length === 0 ? (
        <p className="text-body text-muted">Nothing needs attention.</p>
      ) : (
        <ul className="divide-y divide-line">
          {notices.map((n) => (
            <li key={n.id} className="flex items-start justify-between gap-3 py-2.5">
              <span className="min-w-0">
                <span className="block text-body">{n.title}</span>
                <span className="block text-small text-muted">{n.advice}</span>
                <span className="tnum block text-small text-muted">
                  {n.count} {n.count === 1 ? "time" : "times"} · first <When iso={n.first_at} time /> · last <When iso={n.last_at} time />
                </span>
              </span>
              <Button variant="secondary" busy={dismiss.isPending && dismiss.variables === n.id} onClick={() => dismiss.mutate(n.id)}>Dismiss</Button>
            </li>
          ))}
        </ul>
      )}
      <Problem error={dismiss.error} className="mt-2" />
    </Section>
  );
}

function WorkerCard({ worker: w }: { worker: Schemas["WorkerOut"] }) {
  const slow = w.oldest_queued_seconds !== null && w.oldest_queued_seconds > 600;
  const late = (w.overdue_ticks ?? 0) > 0;
  const state = !w.alive ? { tone: "error" as const, word: w.last_beat_at ? "Not responding" : "Never reported" } : slow || late ? { tone: "attention" as const, word: "Behind" } : { tone: "good" as const, word: "Keeping up" };
  const facts = [
    w.threads != null ? `${w.threads} workspaces at once` : null,
    w.busy != null ? `${w.busy} busy` : null,
    `last report ${w.last_beat_at ? ago(w.last_beat_at) : "never"}`,
  ].filter(Boolean);
  return (
    <Section title="Worker" actions={<Pill tone={state.tone}>{state.word}</Pill>}>
      <p className="tnum text-body text-ink-2">{facts.join(" · ")}</p>
      <p className="tnum mt-1 text-small text-muted">
        {w.queued === 0 ? "No runs waiting" : `${w.queued} runs waiting, the oldest ${wait(w.oldest_queued_seconds ?? 0)}`}
        {" · "}
        {w.overdue_ticks == null ? "late passes not known" : `${w.overdue_ticks} late 15-minute ${w.overdue_ticks === 1 ? "pass" : "passes"}`}
      </p>
      {!w.alive && <p className="mt-3 text-small text-muted">Nothing is worked on until it reports again. See the runbook &ldquo;work is not being picked up&rdquo;.</p>}
    </Section>
  );
}

/** Vendors that have a monthly cap, with how close each is. A vendor at 80% or paused is "Needs check". */
function CapsCard() {
  const vendors = useQuery({ queryKey: ["admin", "vendors"], queryFn: () => ok(client.GET("/api/admin/vendors")), ...poll.lists });
  const capped = (vendors.data?.vendors ?? []).filter((v) => v.cap_credits != null);
  return (
    <Section title="Vendor caps" actions={<A to="/vendors" className="text-small font-semibold text-primary hover:underline">Vendors</A>}>
      {vendors.isError ? (
        <p className="text-body text-muted">Not known right now.</p>
      ) : !vendors.data ? (
        <p className="text-body text-muted">Checking…</p>
      ) : capped.length === 0 ? (
        <p className="text-body text-muted">No vendor has a cap. Set one on Vendors and keys.</p>
      ) : (
        <ul className="-my-2 divide-y divide-line">
          {capped.map((v) => {
            const cap = v.cap_credits ?? 0;
            const share = cap === 0 ? 1 : Math.min(1, v.credits_milli / 1000 / cap);
            const near = share >= 0.8 || v.paused || Boolean(v.paused_for_credit);
            return (
              <li key={v.code} className="flex items-start justify-between gap-3 py-2.5">
                <span className="min-w-0">
                  <span className="block font-medium text-ink">{v.name}</span>
                  <span className="tnum block text-small text-muted">
                    {v.paused ? "Paused · " : ""}
                    {Math.round(share * 100)}% of monthly cap · {credits(v.credits_milli)} of {wholeCredits(cap)}
                  </span>
                </span>
                <Pill tone={near ? "attention" : "good"}>{near ? "Needs check" : "OK"}</Pill>
              </li>
            );
          })}
        </ul>
      )}
    </Section>
  );
}

/** People whose workspace was deleted and who asked for a new one. Shown only when there are some. */
function RequestsCard({ requests }: { requests: Schemas["WorkspaceRequestOut"][] }) {
  if (!requests.length) return null;
  return (
    <Section title="Asked for a new workspace" subtitle="Their workspace was deleted. Approving makes a new, empty workspace with them as its admin.">
      <ul className="divide-y divide-line">
        {requests.map((r) => (
          <RequestRow key={r.user_id} r={r} />
        ))}
      </ul>
    </Section>
  );
}

function RequestRow({ r }: { r: Schemas["WorkspaceRequestOut"] }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState(r.name);
  const [kind, setKind] = useState<Kind | "">(r.kind ?? "");
  const [dismissing, setDismissing] = useState(false);
  const done = () => void queryClient.invalidateQueries({ queryKey: ["admin"] });
  const path = { params: { path: { user_id: r.user_id } } };
  const approve = useMutation({
    mutationFn: (chosen: Kind) => ok(client.POST("/api/admin/workspace-requests/{user_id}/approve", { ...path, body: { name: name.trim(), website: chosen === "seller" ? r.website : "", kind: chosen } })),
    onSuccess: done,
  });
  const dismiss = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/workspace-requests/{user_id}/dismiss", path)),
    onSuccess: () => {
      setDismissing(false);
      done();
    },
  });
  return (
    <li className="space-y-2 py-3">
      <div className="text-body">
        <strong>{r.email}</strong> <span className="text-muted"><When iso={r.created_at} /></span>
        {r.note && <span className="block text-small text-muted">“{r.note}”</span>}
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <Field label="Workspace name" className="w-64">{(p) => <Input {...p} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
        <Field label="Kind">
          {(p) => (
            <Select {...p} value={kind} onChange={(e) => setKind(e.target.value as Kind | "")}>
              {!kind && <option value="">Choose…</option>}
              <KindOptions />
            </Select>
          )}
        </Field>
        <Button variant="primary" busy={approve.isPending} disabled={!name.trim() || !kind} onClick={() => kind && approve.mutate(kind)}>
          Make the workspace
        </Button>
        <Button variant="secondary" onClick={() => setDismissing(true)}>
          Dismiss
        </Button>
      </div>
      <p className="text-small text-muted">{r.kind ? "The kind comes from their request or their last workspace. It cannot be changed later." : "Ask them which kind they need. It cannot be changed later."}</p>
      <Problem error={approve.error} />
      <ConfirmDialog open={dismissing} title={`Dismiss ${r.email}'s request?`} confirmLabel="Dismiss" danger busy={dismiss.isPending} onCancel={() => setDismissing(false)} onConfirm={() => dismiss.mutate()}>
        No workspace is made. They can ask again.
        <Problem error={dismiss.error} className="mt-2" />
      </ConfirmDialog>
    </li>
  );
}

const pct = (rate: number | null) => (rate == null ? "—" : `${Math.round(rate * 100)}%`);

function Bar({ share, label }: { share: number; label: string }) {
  return (
    <div className="mt-1 h-2 overflow-hidden rounded-full bg-surface-3" role="img" aria-label={label}>
      <div className="h-full rounded-full bg-primary" style={{ width: `${Math.max(0, Math.min(100, share * 100))}%` }} />
    </div>
  );
}

/** All customers: drafts and notes written right first time, and those that reached Review flagged. */
function WritingCard({ writing: w }: { writing: Schemas["WritingQualityOut"] }) {
  return (
    <Section title="Writing quality" subtitle="All customers: drafts and notes the writer got right first time, and those that reached Review flagged for someone to check." actions={<span className="text-small text-muted">Last {w.window_days} days</span>}>
      {w.drafts === 0 ? (
        <p className="text-body text-muted">No drafts written in the last {w.window_days} days.</p>
      ) : (
        <div className="space-y-3 text-body">
          <div>
            <div className="flex justify-between gap-3">
              <span>First try: {w.first_try} of {w.measured} drafts</span>
              <span className="tnum font-semibold">{pct(w.first_try_rate)}</span>
            </div>
            <Bar share={w.first_try_rate ?? 0} label={`First try ${pct(w.first_try_rate)}`} />
          </div>
          <div>
            <div className="flex justify-between gap-3">
              <span>Needed a check: {w.flagged} of {w.drafts}</span>
              <span className="tnum font-semibold">{pct(w.flagged_rate)}</span>
            </div>
            <Bar share={w.flagged_rate ?? 0} label={`Needed a check ${pct(w.flagged_rate)}`} />
          </div>
          {w.measured < w.drafts && <p className="text-small text-muted">Drafts written before this was tracked aren&rsquo;t counted in the first-try figure.</p>}
        </div>
      )}
    </Section>
  );
}

/** This month's AI credits per vendor, with what each billed the platform. */
function ByVendorCard({ credits: byCredits, cost }: { credits: Record<string, number>; cost: Record<string, number> }) {
  void byCredits;
  const rows = Object.entries(cost).sort((a, b) => b[1] - a[1]);
  const top = rows[0]?.[1] ?? 0;
  return (
    <Section title="Vendor cost this month" subtitle="What each vendor and model billed the platform, all customers." actions={<A to="/analytics" className="text-small font-semibold text-primary hover:underline">Analytics → Costs</A>}>
      {rows.length === 0 ? (
        <p className="text-body text-muted">No vendor cost yet this month.</p>
      ) : (
        <ul className="space-y-2.5 text-body">
          {rows.map(([vendor, micro]) => (
            <li key={vendor}>
              <div className="flex justify-between gap-3">
                <span className="min-w-0 truncate">{vendor.replaceAll("_", " ")}</span>
                <span className="tnum shrink-0 text-ink-2">
                  {usd(micro)}
                </span>
              </div>
              <Bar share={top ? micro / top : 0} label={`${vendor} ${usd(micro)}`} />
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
