import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { CheckCircle2 } from "lucide-react";
import { client, ok, type Schemas } from "../api/client";
import { Button, Card, Empty, Field, Input, PageHeader, Problem, QueryState, Select, Stat } from "../ui/compat";
import { ago, credits, usd } from "../lib/format";
import type { Kind } from "../lib/words";
import { A } from "./nav";
import { KindOptions, Pill, When } from "./bits";
import { WritingQualityCard } from "../ui/WritingQuality";

const KIND = { credit_request: "Asked for more credits", access_ending: "Access ending", mailbox: "Mailbox needs attention", deletion_due: "Waiting to be deleted", workspace_request: "New workspace" } as const;
const FIX = { credit_request: "Grant", access_ending: "Extend", mailbox: "Open", deletion_due: "Open", workspace_request: "Open" } as const;

const counted = (n: number, what: string) => `${n} ${what}${n === 1 ? "" : "s"}`;

/** "9 sellers · 3 job seekers", and how many lose access soon. */
const byKind = (o: Schemas["OverviewOut"]) =>
  [counted(o.sellers ?? 0, "seller"), counted(o.job_seekers ?? 0, "job seeker"), o.expiring ? `${o.expiring} end within 7 days` : ""].filter(Boolean).join(" · ");

/** How long, as people say it: "under a minute", "12 min", "2 h 5 min". */
const wait = (seconds: number) => (seconds < 60 ? "under a minute" : seconds < 3600 ? `${Math.round(seconds / 60)} min` : `${Math.floor(seconds / 3600)} h ${Math.round((seconds % 3600) / 60)} min`);

function WorkerCard({ worker: w }: { worker: Schemas["WorkerOut"] }) {
  const slow = w.oldest_queued_seconds !== null && w.oldest_queued_seconds > 600; // a run waited over ten minutes
  const late = (w.overdue_ticks ?? 0) > 0;
  const tone = !w.alive ? "error" : slow || late ? "attention" : "good";
  return (
    <Card
      tour="admin-worker"
      title="Worker"
      subtitle="The one process that runs every customer's research and drafts."
      actions={<Pill tone={tone}>{!w.alive ? (w.last_beat_at ? "Not responding" : "Never reported") : slow || late ? "Behind" : "Keeping up"}</Pill>}
    >
      <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-body md:grid-cols-4">
        <div>
          <dt className="text-small text-muted">Last report</dt>
          <dd className="font-medium">{w.last_beat_at ? ago(w.last_beat_at) : "never"}</dd>
        </div>
        <div>
          <dt className="text-small text-muted">Working on</dt>
          <dd className="font-medium">{w.busy === null || w.threads === null ? "—" : `${w.busy} of ${w.threads} workspaces`}</dd>
        </div>
        <div>
          <dt className="text-small text-muted">Runs waiting</dt>
          <dd className={slow ? "font-medium text-attention" : "font-medium"}>{w.queued === 0 ? "none" : `${w.queued}, the oldest ${wait(w.oldest_queued_seconds ?? 0)}`}</dd>
        </div>
        <div>
          <dt className="text-small text-muted">Late 15-minute passes</dt>
          <dd className={late ? "font-medium text-attention" : "font-medium"}>{w.overdue_ticks ?? "—"}</dd>
        </div>
      </dl>
      {!w.alive && <p className="mt-3 text-small text-muted">Nothing is being worked on until it reports again. See the runbook "work is not being picked up".</p>}
    </Card>
  );
}

export function OverviewPage() {
  const overview = useQuery({ queryKey: ["admin", "overview"], queryFn: () => ok(client.GET("/api/admin/overview")), refetchInterval: 30_000 });
  return (
    <>
      <PageHeader title="Overview" subtitle="What needs a decision today. Counts and sums only: you never see a customer's leads here." />
      <QueryState query={overview} rows={6}>
        {(o) => {
          const providers = Object.entries(o.credits_by_provider).sort((a, b) => b[1] - a[1]);
          const top = Math.max(1, ...providers.map(([, v]) => v));
          const attention = o.attention.filter((a) => a.kind !== "workspace_request"); // those have their own card
          return (
            <div className="space-y-5">
              <div data-tour="admin-figures" className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
                <Stat label="Active customers" value={o.customers} hint={byKind(o)} tone={o.expiring ? "attention" : undefined} />
                <Stat label="Leads added" value={o.leads_added} hint="this month" />
                <Stat label="Drafts made" value={o.drafts_made} hint="this month" />
                <Stat label="AI credits used" value={credits(o.credits_milli)} hint="this month, all customers" />
                <Stat label="Platform cost" value={usd(o.cost_micro_usd)} hint="what vendors and the model billed, this month" />
                <Stat label="Waiting for credits" value={o.waiting} hint={o.waiting_customers ? `${o.waiting_customers} customer${o.waiting_customers === 1 ? "" : "s"}` : undefined} tone={o.waiting ? "attention" : undefined} />
              </div>
              <WorkerCard worker={o.worker} />
              <WritingQualityCard
                data={o.writing}
                pending={false}
                tickLabel="Needed a tick"
                meaning="All customers: drafts and notes the writer got right first time, and those that reached Review flagged for someone to check."
              />
              <WorkspaceRequests />
              <div className="grid gap-5 lg:grid-cols-2">
                <Card tour="admin-attention" title="Needs attention">
                  {attention.length === 0 ? (
                    <Empty icon={<CheckCircle2 className="size-7 text-good" />} title="Nothing needs you">
                      Credit requests, access that is about to end and mailbox problems show here.
                    </Empty>
                  ) : (
                    <ul className="divide-y divide-line">
                      {attention.map((a, i) => (
                        <li key={i} className="flex items-center justify-between gap-3 py-2.5 text-body">
                          <span>
                            <strong>{a.workspace_name}</strong>
                            <span className="block text-small text-muted">
                              {KIND[a.kind]}: {a.detail}
                            </span>
                          </span>
                          <A to="/customers/$id" params={{ id: a.workspace_id }} className="shrink-0 rounded-lg border border-line-strong px-2.5 py-1 text-small font-semibold hover:bg-surface-2">
                            {FIX[a.kind]}
                          </A>
                        </li>
                      ))}
                    </ul>
                  )}
                </Card>
                <Card title="AI credits by vendor" subtitle="This month, all customers, with what each vendor billed the platform.">
                  {providers.length === 0 ? (
                    <p className="text-body text-muted">No vendor calls yet this month.</p>
                  ) : (
                    <ul className="space-y-2 text-body">
                      {providers.map(([name, micro]) => (
                        <li key={name}>
                          <div className="flex justify-between">
                            <span>{name}</span>
                            <span className="font-mono">
                              {credits(micro)} · {usd(o.cost_by_provider[name])}
                            </span>
                          </div>
                          <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-surface-3">
                            <div className="h-full rounded-full bg-primary" style={{ width: `${(micro / top) * 100}%` }} />
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </Card>
              </div>
              <Card title="Recent admin activity" actions={<A to="/audit" className="text-small font-semibold text-primary hover:underline">Audit log</A>}>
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
              </Card>
            </div>
          );
        }}
      </QueryState>
    </>
  );
}


/** People whose workspace was deleted and who asked for a new one. Shown only when there are some. */
function WorkspaceRequests() {
  const requests = useQuery({ queryKey: ["admin", "workspace-requests"], queryFn: () => ok(client.GET("/api/admin/workspace-requests")), refetchInterval: 30_000 });
  if (!requests.data?.length) return null;
  return (
    <Card title="Asked for a new workspace" subtitle="Their workspace was deleted. Approving makes a new, empty workspace with them as its admin.">
      <ul className="divide-y divide-line">
        {requests.data.map((r) => (
          <RequestRow key={r.user_id} r={r} />
        ))}
      </ul>
    </Card>
  );
}

function RequestRow({ r }: { r: Schemas["WorkspaceRequestOut"] }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState(r.name);
  const [kind, setKind] = useState<Kind | "">(r.kind ?? ""); // not known: staff must choose
  const done = () => void queryClient.invalidateQueries({ queryKey: ["admin"] });
  const path = { params: { path: { user_id: r.user_id } } };
  const approve = useMutation({
    mutationFn: (chosen: Kind) => ok(client.POST("/api/admin/workspace-requests/{user_id}/approve", { ...path, body: { name: name.trim(), website: chosen === "seller" ? r.website : "", kind: chosen } })),
    onSuccess: done,
  });
  const dismiss = useMutation({ mutationFn: () => ok(client.POST("/api/admin/workspace-requests/{user_id}/dismiss", path)), onSuccess: done });
  return (
    <li className="space-y-2 py-3 text-body">
      <div>
        <strong>{r.email}</strong> <When iso={r.created_at} />
        {r.note && <span className="block text-small text-muted">“{r.note}”</span>}
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <Field label="Workspace name">
          <Input value={name} onChange={(e) => setName(e.target.value)} className="h-10 w-64" />
        </Field>
        <Field label="Kind">
          <Select value={kind} required onChange={(e) => setKind(e.target.value as Kind | "")}>
            {!kind && <option value="">Choose…</option>}
            <KindOptions />
          </Select>
        </Field>
        <Button size="sm" busy={approve.isPending} disabled={!name.trim() || !kind} onClick={() => kind && approve.mutate(kind)}>
          Make the workspace
        </Button>
        <Button size="sm" variant="secondary" busy={dismiss.isPending} onClick={() => dismiss.mutate()}>
          Dismiss
        </Button>
      </div>
      <p className="text-small text-muted">{r.kind ? "The kind comes from their request or their last workspace. It cannot be changed later." : "Ask them which kind they need. It cannot be changed later."}</p>
      <Problem error={approve.error ?? dismiss.error} />
    </li>
  );
}
