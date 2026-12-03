/**
 * Hot leads: what to do. Every hot lead, best fit first, with the one thing to do next and
 * where to do it: approve its email, fix a flagged one, send its LinkedIn message, add a person,
 * retry, wait, or skip by the person's own plan. The same rows a chat app gets from
 * `outbound_triage_hot_leads` (GET /api/triage/hot-leads), so the two never disagree.
 */
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ArrowRight, Crosshair } from "lucide-react";
import { useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { useSay } from "../lib/words";
import { buttonClass, Card, Chip, Empty, PageHeader, Problem, Skeleton, type Tone } from "../ui/core";
import { FilterChip } from "../ui/filters";
import { LeadIcon } from "../ui/lead";
import { FitRing } from "../ui/viz";
import { TriageGuide } from "./SeekerGuides";

type Row = Schemas["TriageRowOut"];
type Kind = Row["kind"];

const KIND_TONE: Record<Kind, Tone> = {
  approve: "good",
  linkedin: "good",
  fix_flagged: "attention",
  add_person: "attention",
  retry: "attention",
  wait: "neutral",
  skip: "neutral",
  done: "neutral",
};

/** The same actions in a job seeker's words. */
const SEEKER_ACTION: Partial<Record<Kind, string>> = { approve: "Approve the note", fix_flagged: "Fix the flagged note, then approve" };

/** Where a row's action is done, as a link inside the app. */
function Target({ row }: { row: Row }) {
  const say = useSay();
  const path = row.do_it_at ?? row.lead_url ?? "";
  const label = row.kind === "wait" || row.kind === "skip" || row.kind === "done" ? say("Open the lead", "Open the company") : "Open";
  const review = path.match(/^\/review\?message=([^&]+)/);
  if (review) {
    return (
      <Link to="/review" search={{ message: decodeURIComponent(review[1]) }} className={buttonClass(say("primary", "secondary"), "sm")}>
        {label} <ArrowRight className="size-3.5" aria-hidden />
      </Link>
    );
  }
  return (
    <Link to="/leads/$companyId" params={{ companyId: row.id }} className={buttonClass(row.kind === "wait" || row.kind === "skip" || row.kind === "done" ? "secondary" : say("primary", "secondary"), "sm")}>
      {label} <ArrowRight className="size-3.5" aria-hidden />
    </Link>
  );
}

export function TriagePage() {
  const say = useSay();
  const triage = useQuery({ queryKey: ["triage", "hot-leads"], queryFn: () => ok(client.GET("/api/triage/hot-leads")), refetchInterval: 30000 });
  const [only, setOnly] = useState<string | null>(null);
  const items = triage.data?.items ?? [];
  const counts = Object.entries(triage.data?.counts ?? {});
  const actionName = (action: string, kind?: Kind) => say(action, (kind && SEEKER_ACTION[kind]) ?? action);
  const shown = only ? items.filter((r) => r.action === only) : items;
  return (
    <div className="space-y-5">
      <PageHeader
        title={say("Hot leads: what to do", "Best matches: what to do")}
        subtitle={say("Every lead that fits above 75, best first, with the one thing to do next and where to do it. A plan you saved (skip, or wait until a date) is respected. Nothing changes until you act on the page it opens.", "Every company that fits above 75, best first, with the one thing to do next and where to do it.")}
        actions={<Chip tone="primary">{items.length} {say("hot", items.length === 1 ? "best match" : "best matches")}</Chip>}
      />
      <TriageGuide rows={triage.data?.items} />
      <Problem error={triage.error} />
      {counts.length > 0 && (
        <div className="flex flex-wrap gap-2" role="group" aria-label="Filter by next action" data-tour="triage">
          <FilterChip active={only === null} onClick={() => setOnly(null)} count={items.length}>
            All
          </FilterChip>
          {counts.map(([action, n]) => (
            <FilterChip key={action} active={only === action} onClick={() => setOnly(only === action ? null : action)} count={n}>
              {actionName(action, items.find((r) => r.action === action)?.kind)}
            </FilterChip>
          ))}
        </div>
      )}
      {triage.isPending ? (
        <Card className="p-5">
          <Skeleton rows={6} shape="table" />
        </Card>
      ) : shown.length === 0 ? (
        <Empty art={<Crosshair className="size-10 text-faint" />} title={say("No hot leads yet", "No best match yet")}>
          {say("Leads that fit above 75 show up here with what to do next.", "Companies that fit above 75 show up here with what to do next.")}
        </Empty>
      ) : (
        <Card className="divide-y divide-line" data-testid="triage-list">
          {shown.map((row) => (
            <div key={row.id} className="flex flex-wrap items-start gap-3 p-4 sm:flex-nowrap" data-testid="triage-row">
              <span className="tnum w-6 shrink-0 pt-1 text-small text-muted">{row.n}.</span>
              <LeadIcon domain={row.name ?? ""} name={row.name ?? ""} />
              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Link to="/leads/$companyId" params={{ companyId: row.id }} className="font-semibold text-ink hover:text-primary">
                    {row.name}
                  </Link>
                  <Chip tone={KIND_TONE[row.kind]}>{actionName(row.action, row.kind)}</Chip>
                </div>
                {row.why && <p className="text-small text-ink-2">{row.why}</p>}
                <div className="flex flex-wrap items-center gap-1.5 text-small text-muted">
                  {row.contact && <span>{row.contact}</span>}
                  {row.email && <span>· address {row.email.toLowerCase()}</span>}
                  {row.email_waiting && <Chip>{say("Email waiting", "Note waiting")}</Chip>}
                  {row.linkedin_ready && <Chip>{row.linkedin_to ? `LinkedIn to ${row.linkedin_to}` : "LinkedIn ready"}</Chip>}
                </div>
                {row.your_plan && <p className="text-small text-ink-2">Your plan: {row.your_plan}</p>}
              </div>
              <div className="flex shrink-0 items-center gap-3">
                <FitRing score={row.fit_score ?? null} size={36} />
                <Target row={row} />
              </div>
            </div>
          ))}
        </Card>
      )}
    </div>
  );
}
