/**
 * What people do in the app, across every workspace (staff are left out): KPIs against the
 * previous period, daily active people by kind, the onboarding funnel, lifecycle stages, where
 * people came from, and the events themselves. Figures: GET /api/admin/activity/summary.
 */
import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { DICTIONARY } from "../mode/dictionary";
import { Button, buttonClass, Empty, PageHeader } from "../ui/core";
import { Field, Input, Segmented, Select } from "../ui/form";
import { Dialog, Gate, KindBadge, KindOptions, Pill, Section, Table, Td, Th } from "./kit";
import { useParam } from "./nav";

type Summary = Schemas["ActivitySummaryOut"];
type Kpis = Schemas["ActivityKpisOut"];
type Kind = Schemas["WorkspaceKind"];

const DAYS = [
  { value: "7", label: "7 days" },
  { value: "30", label: "30 days" },
  { value: "90", label: "90 days" },
] as const;
const CATEGORIES = ["auth", "account", "onboarding", "discovery", "review", "outreach", "integrations", "mcp", "billing", "admin"] as const;
const CHANNELS = ["web", "mcp", "api", "cli", "webhook", "system"] as const;

const KPI: { key: keyof Kpis; label: string }[] = [
  { key: "active_people", label: "Active people" },
  { key: "new_signups", label: "New sign-ups" },
  { key: "onboarding_finished", label: "Finished onboarding" },
  { key: "drafts_approved", label: "Drafts approved" },
  { key: "mcp_calls", label: "Chat app calls" },
];
const STEPS: Record<string, string> = {
  signed_up: "Signed up or accepted an invitation",
  profile_drafted: "Profile drafted",
  source_or_campaign: "Added a source or made a campaign",
  onboarding_completed: "Finished onboarding",
  first_draft_approved: "Approved a first draft",
};
const STAGES: Record<string, string> = {
  signed_up: "Signed up",
  onboarded: "Onboarded",
  activated: "Activated",
  power_user: "Power user",
  at_risk: "At risk",
  credit_limited: "Out of credits",
};
const EVENTS: Record<string, string> = {
  user_signed_in: "Signed in",
  user_sign_in_failed: "Sign-in failed",
  user_signed_out: "Signed out",
  password_reset_requested: "Asked to reset the password",
  password_reset_completed: "Reset the password",
  password_changed: "Changed the password",
  invitation_accepted: "Accepted an invitation",
  workspace_created: "Made a workspace",
  workspace_joined: "Joined a workspace",
  member_invited: "Invited someone",
  marketing_preference_changed: "Changed marketing emails",
  account_deleted: "Deleted the account",
  profile_drafted: "Drafted the profile",
  onboarding_completed: "Finished onboarding",
  campaign_created: "Made a campaign",
  run_started: "Started a search",
  draft_approved: "Approved a draft",
  draft_rejected: "Rejected a draft",
  proof_page_published: "Published a proof page",
  mailbox_connected: "Connected a mailbox",
  mcp_tool_called: "Used a chat app",
  credits_requested: "Asked for credits",
};
const words = (event: string) => EVENTS[event] ?? event.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());

function ago(iso: string): string {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}

function Change({ now, then }: { now: number; then: number }) {
  if (now === then) return <span>Same as the previous period</span>;
  const up = now > then;
  const pct = then ? `${Math.round((Math.abs(now - then) / then) * 100)}%` : `${Math.abs(now - then)}`;
  return <span className={up ? "text-success" : "text-attention"}>{up ? "Up" : "Down"} {pct} on the previous period</span>;
}

function Chart({ data, days }: { data: Summary["daily"]; days: number }) {
  const end = new Date();
  const dates = Array.from({ length: days }, (_, i) => new Date(end.getTime() - (days - 1 - i) * 86400000).toISOString().slice(0, 10));
  const series = (kind: Kind) => dates.map((d) => data.filter((r) => r.day === d && r.kind === kind).reduce((n, r) => n + r.people, 0));
  const lines = [
    { kind: "seller" as Kind, name: DICTIONARY.customer.name, color: "var(--primary)", values: series("seller") },
    { kind: "job_seeker" as Kind, name: DICTIONARY.job.name, color: "var(--teal)", values: series("job_seeker") },
  ];
  const max = Math.max(1, ...lines.flatMap((l) => l.values));
  const W = 600, H = 160;
  const x = (i: number) => (dates.length > 1 ? (i / (dates.length - 1)) * W : 0);
  const y = (v: number) => H - (v / max) * (H - 8) - 4;
  const totals = lines.map((l) => `${l.name}: ${l.values.reduce((a, b) => a + b, 0)} person-days, peak ${Math.max(...l.values)}`).join("; ");
  return (
    <>
      <div className="mb-3 flex flex-wrap gap-4 text-small text-ink">
        {lines.map((l) => (
          <span key={l.kind} className="inline-flex items-center gap-1.5">
            <span aria-hidden className="inline-block size-2.5 rounded-full" style={{ background: l.color }} /> {l.name}
          </span>
        ))}
      </div>
      <div className="flex gap-2">
        <div aria-hidden className="tnum flex h-52 flex-col justify-between text-right text-label text-muted"><span>{max}</span><span>{Math.round(max / 2)}</span><span>0</span></div>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-52 w-full" preserveAspectRatio="none" role="img" aria-label={`Active people per day over ${days} days. ${totals}. Highest day: ${max}.`}>
        {[0.25, 0.5, 0.75].map((f) => <line key={f} x1="0" x2={W} y1={H * f} y2={H * f} stroke="var(--line)" strokeDasharray="2 4" vectorEffect="non-scaling-stroke" />)}
        <line x1="0" x2={W} y1={H - 4} y2={H - 4} stroke="var(--line)" vectorEffect="non-scaling-stroke" />
        {lines.map((l) => (
          <polyline key={l.kind} fill="none" stroke={l.color} strokeWidth="2" vectorEffect="non-scaling-stroke" points={l.values.map((v, i) => `${x(i)},${y(v)}`).join(" ")} />
        ))}
      </svg>
      </div>
      <div className="mt-1 flex justify-between pl-6 text-label text-muted tnum"><span>{dates[0]}</span><span>{dates[Math.floor(dates.length / 2)]}</span><span>{dates.at(-1)}</span></div>
      <table className="sr-only">
        <caption>Active people per day</caption>
        <thead><tr><th>Day</th>{lines.map((l) => <th key={l.kind}>{l.name}</th>)}</tr></thead>
        <tbody>{dates.map((d, i) => <tr key={d}><td>{d}</td>{lines.map((l) => <td key={l.kind}>{l.values[i]}</td>)}</tr>)}</tbody>
      </table>
    </>
  );
}

function Bar({ share, color = "var(--primary)" }: { share: number; color?: string }) {
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-surface-2" aria-hidden>
      <div className="h-2 rounded-full" style={{ width: `${Math.round(share * 100)}%`, background: color }} />
    </div>
  );
}

export function ActivityPage() {
  const [days, setDays] = useParam("days", "30");
  const [kind, setKind] = useParam("kind");
  const [category, setCategory] = useParam("category");
  const [channel, setChannel] = useParam("channel");
  const [q, setQ] = useParam("q");
  const [marketing, setMarketing] = useParam("marketing");
  const [limit, setLimit] = useState(50);
  const n = Number(days) || 30;
  const [since] = useState(() => new Date());
  const sinceIso = new Date(since.getTime() - n * 86400000).toISOString();
  const k = (kind || undefined) as Kind | undefined;
  const marketingOnly = marketing === "1";
  const summaryQuery = { since: sinceIso, kind: k, marketing_only: marketingOnly };
  const summary = useQuery({ queryKey: ["admin", "activity-summary", summaryQuery], queryFn: () => ok(client.GET("/api/admin/activity/summary", { params: { query: summaryQuery } })) });
  const listQuery = {
    since: sinceIso, kind: k, q: q || undefined, limit,
    category: (category || undefined) as (typeof CATEGORIES)[number] | undefined,
    channel: (channel || undefined) as (typeof CHANNELS)[number] | undefined,
  };
  const events = useQuery({ queryKey: ["admin", "activity", listQuery], queryFn: () => ok(client.GET("/api/admin/activity", { params: { query: listQuery } })) });
  const params = new URLSearchParams();
  params.set("since", sinceIso);
  if (k) params.set("kind", k);
  if (category) params.set("category", category);
  if (channel) params.set("channel", channel);
  if (q) params.set("q", q);
  if (marketingOnly) params.set("marketing_only", "true");
  const audience = new URLSearchParams({ since: sinceIso, marketing_only: "true", ...(k ? { kind: k } : {}) });
  const [audienceAsk, setAudienceAsk] = useState(false);
  const shown = events.data && marketingOnly ? events.data.filter((e) => e.marketing_opt_in) : events.data;

  return (
    <>
      <PageHeader
        title="Activity"
        subtitle="What people do in the app, across every workspace. Staff are left out."
        actions={
          <>
            <a href={`/api/admin/activity.csv?${params}`} className={buttonClass("secondary", "sm")}><Download className="size-4" aria-hidden /> Export activity CSV</a>
            <Button variant="primary" size="sm" onClick={() => setAudienceAsk(true)}><Download className="size-4" aria-hidden /> Export audience CSV</Button>
          </>
        }
      />
      {audienceAsk && (
        <Dialog
          title="Export the audience list?"
          onClose={() => setAudienceAsk(false)}
          footer={
            <>
              <Button variant="secondary" onClick={() => setAudienceAsk(false)}>Cancel</Button>
              <a href={`/api/admin/activity/audience.csv?${audience}`} onClick={() => setAudienceAsk(false)} className={buttonClass("primary", "md")}>Download the CSV</a>
            </>
          }
        >
          <p className="text-body text-ink-2">The file holds the email addresses of people who agreed to hear from us. It is personal data: keep it only as long as you need it and share it only for the mailing it is for.</p>
        </Dialog>
      )}
      <div className="card mb-5 flex flex-wrap items-end gap-3 p-3">
        <Segmented label="Period" value={days as (typeof DAYS)[number]["value"]} onChange={(v) => { setDays(v); setLimit(50); }} options={DAYS} />
        <Field label="Workspace kind">{(p) => <Select {...p} value={kind} onChange={(e) => setKind(e.target.value)}><option value="">All kinds</option><KindOptions /></Select>}</Field>
        <Field label="Category">{(p) => <Select {...p} value={category} onChange={(e) => setCategory(e.target.value)}><option value="">All categories</option>{CATEGORIES.map((c) => <option key={c} value={c}>{c === "mcp" ? "Chat apps" : c[0]!.toUpperCase() + c.slice(1)}</option>)}</Select>}</Field>
        <Field label="Channel">{(p) => <Select {...p} value={channel} onChange={(e) => setChannel(e.target.value)}><option value="">All channels</option>{CHANNELS.map((c) => <option key={c} value={c}>{c === "mcp" ? "Chat app" : c === "api" || c === "cli" ? c.toUpperCase() : c[0]!.toUpperCase() + c.slice(1)}</option>)}</Select>}</Field>
        <Field label="Search" className="min-w-56 flex-1">{(p) => <Input {...p} type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Person, workspace or event" />}</Field>
        <label className="flex min-h-10 items-center gap-2 text-body text-ink">
          <input type="checkbox" className="size-4 accent-primary" checked={marketingOnly} onChange={(e) => setMarketing(e.target.checked ? "1" : "")} />
          Only people who agreed to marketing emails
        </label>
      </div>

      <Gate query={summary} rows={4}>
        {(s) => {
          const top = Math.max(1, ...s.funnel.map((f) => f.count));
          const people = s.lifecycle.reduce((a, b) => a + b.people, 0) || 1;
          return (
            <>
              <div className="mb-5 grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-5">
                {KPI.map(({ key, label }) => (
                  <div key={key} className="card p-4">
                    <div className="text-small text-muted">{label}</div>
                    <div className="tnum mt-2 text-title font-semibold text-ink">{s.kpis[key].toLocaleString()}</div>
                    <div className="mt-0.5 text-small text-muted"><Change now={s.kpis[key]} then={s.previous[key]} /></div>
                  </div>
                ))}
              </div>
              <div className="mb-5 grid gap-4 lg:grid-cols-3">
                <Section className="lg:col-span-2" title="Active people per day" subtitle={`Daily active people by workspace kind over the last ${n} days`}><Chart data={s.daily} days={n} /></Section>
                <Section title="Onboarding funnel" subtitle="People at the first step, workspaces after it.">
                  <ol className="space-y-3">
                    {s.funnel.map((f) => (
                      <li key={f.step}>
                        <div className="mb-1 flex justify-between text-small"><span className="text-ink-2">{STEPS[f.step] ?? f.step}</span><span className="tnum font-semibold text-ink">{f.count} <span className="font-normal text-muted">({Math.round((f.count / top) * 100)}%)</span></span></div>
                        <Bar share={f.count / top} />
                      </li>
                    ))}
                  </ol>
                </Section>
              </div>
              <div className="mb-5 grid gap-4 lg:grid-cols-2">
                <Section title="Lifecycle" subtitle="Active and recent people by stage">
                  {s.lifecycle.length === 0 ? <p className="text-small text-muted">No people yet.</p> : (
                    <ul className="space-y-2.5">
                      {s.lifecycle.map((l) => (
                        <li key={l.stage} className="flex items-center gap-3 text-body">
                          <span className="w-32 shrink-0 truncate text-ink sm:w-40">{STAGES[l.stage] ?? l.stage}</span>
                          <Bar share={l.people / people} color={l.stage === "activated" ? "var(--teal)" : l.stage === "at_risk" ? "var(--muted)" : undefined} />
                          <span className="tnum w-10 shrink-0 text-right font-medium text-ink" title={`${Math.round((l.people / people) * 100)}%`}>{l.people}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </Section>
                <Section title="Where people came from" subtitle={`Attribution for sign-ups in the last ${n} days`}>
                  {s.sources.length === 0 ? <p className="text-small text-muted">No sign-ups in this period.</p> : (
                    <Table>
                      <thead><tr><Th>Source / medium / campaign</Th><Th className="text-right">Sign-ups</Th><Th className="text-right">Activated</Th></tr></thead>
                      <tbody>
                        {s.sources.map((r) => (
                          <tr key={`${r.source}/${r.medium}/${r.campaign}`}>
                            <Td>{[r.source === "direct" ? "direct" : r.source, r.medium, r.campaign].filter(Boolean).join(" / ")}</Td>
                            <Td className="tnum text-right">{r.signups}</Td><Td className="tnum text-right">{r.signups ? `${Math.round((r.activated / r.signups) * 100)}%` : "–"}</Td>
                          </tr>
                        ))}
                      </tbody>
                    </Table>
                  )}
                </Section>
              </div>
            </>
          );
        }}
      </Gate>

      <Section title="Events" subtitle="What people did, newest first" actions={shown ? <span className="tnum text-small text-muted">Showing {shown.length}</span> : undefined}>
        <Gate query={events} rows={6}>
          {() =>
            !shown || shown.length === 0 ? (
              <Empty title="Nothing recorded for that">Change or clear the filters.</Empty>
            ) : (
              <>
                <Table>
                  <thead><tr><Th>When</Th><Th>Person</Th><Th>Workspace</Th><Th>Role</Th><Th>Category</Th><Th>What happened</Th><Th>Channel</Th></tr></thead>
                  <tbody>
                    {shown.map((e) => (
                      <tr key={e.id}>
                        <Td className="whitespace-nowrap"><time dateTime={e.occurred_at} title={e.occurred_at}>{ago(e.occurred_at)}</time></Td>
                        <Td>
                          <div className="flex flex-wrap items-center gap-2">
                            <span>{e.user_name || e.user_email || <span className="text-muted">Deleted account</span>}</span>
                            {e.marketing_opt_in && <Pill tone="good">marketing</Pill>}
                          </div>
                          {e.user_name && e.user_email && <div className="text-small text-muted">{e.user_email}</div>}
                        </Td>
                        <Td>
                          {e.workspace_name ? <div className="flex flex-wrap items-center gap-2"><span>{e.workspace_name}</span>{e.workspace_kind && <KindBadge kind={e.workspace_kind} />}</div> : <span className="text-muted">None</span>}
                        </Td>
                        <Td className="text-small text-ink-2">{e.actor_role ?? ""}</Td>
                        <Td><Pill tone="muted">{e.category === "mcp" ? "Chat apps" : e.category}</Pill></Td>
                        <Td className="font-medium">{words(e.event)}</Td>
                        <Td className="text-small text-ink-2">{e.channel === "mcp" ? "Chat app" : e.channel}</Td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
                {events.data && events.data.length >= limit && limit < 1000 && (
                  <div className="mt-3 flex justify-end"><Button variant="secondary" onClick={() => setLimit(Math.min(1000, limit + 50))}>Load more</Button></div>
                )}
              </>
            )
          }
        </Gate>
      </Section>
    </>
  );
}
