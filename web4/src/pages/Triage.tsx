import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { useMode } from "../mode/ModeContext";
import { StatusBadge, type StatusKind } from "../ui/badges";
import { Block, Button, buttonClass, Card, ErrorState, PageHeader } from "../ui/core";
import { LeadIcon } from "../ui/LeadIcon";
import { FilterPill } from "../ui/nav";
import { useToast } from "../ui/overlay";

type Row = Schemas["TriageRowOut"];

/** What each kind of next step means for the person, as a status badge. */
const KIND: Record<string, StatusKind> = {
  approve: "pass",
  linkedin: "pass",
  fix_flagged: "check",
  add_person: "check",
  retry: "check",
  wait: "working",
  skip: "unknown",
  done: "verified",
};
/** Short names for the pills and badges; the server's sentences are too long to scan. */
const SHORT: Record<string, string> = {
  approve: "Approve",
  fix_flagged: "Check draft",
  linkedin: "LinkedIn",
  add_person: "Add person",
  retry: "Retry",
  wait: "Waiting",
  skip: "Planned skip",
  done: "Done",
};
const PASSIVE = new Set(["wait", "skip", "done"]);
const SKIPPED = "outbound.triage.skipped";

const readSkipped = (): string[] => {
  try {
    return JSON.parse(sessionStorage.getItem(SKIPPED) ?? "[]") as string[];
  } catch {
    return [];
  }
};

/**
 * The one link to where the step is done: Review for a draft, the record otherwise. Its label says
 * what the person does there; retry, wait and done only open the record, so they say "Open".
 */
function Go({ row, primary }: { row: Row; primary: boolean }) {
  const { words } = useMode();
  const className = buttonClass(primary && !PASSIVE.has(row.kind) ? "primary" : "secondary");
  const review = (row.do_it_at ?? "").match(/^\/review\?message=([^&]+)/);
  if (review)
    return (
      <Link to="/review" search={{ message: decodeURIComponent(review[1]) }} className={className}>
        {row.kind === "approve" ? row.action : "Check draft"}
      </Link>
    );
  if (row.linkedin_ready)
    return (
      <Link to="/linkedin" search={{ company: row.id }} className={className}>
        {row.kind === "linkedin" ? "Send on LinkedIn" : "Open LinkedIn message"}
      </Link>
    );
  return (
    <Link to="/leads/$companyId" params={{ companyId: row.id }} className={className}>
      {row.kind === "add_person" ? row.action : `Open ${words.record.toLowerCase()}`}
    </Link>
  );
}

/**
 * One suggested next step per hot record, best fit first. "Hot" is explained once, here, in the
 * subtitle. A Skip hides a card for this visit and can be undone.
 */
export function TriagePage() {
  const { mode, words } = useMode();
  const toast = useToast();
  const navigate = useNavigate();
  const search = useSearch({ strict: false }) as { action?: string };
  const only = search.action ?? null;
  const [skipped, setSkipped] = useState<string[]>(readSkipped);
  const triage = useQuery({ queryKey: ["triage", "hot-leads"], queryFn: () => ok(client.GET("/api/triage/hot-leads")), refetchInterval: 30_000 });

  // A triage row names its company but not its website, which the logo needs. One page (200, the
  // API's most) of the same hot records, best fit first; any beyond it shows its initial.
  const sites = useQuery({
    queryKey: ["companies", "hot-domains"],
    queryFn: () => ok(client.GET("/api/companies", { params: { query: { hot: true, sort: "fit", limit: 200 } } })),
    staleTime: 60_000,
  });
  const domains = useMemo(() => new Map((sites.data?.items ?? []).map((c) => [c.id, c.domain])), [sites.data]);

  const keep = (next: string[]) => {
    setSkipped(next);
    try {
      sessionStorage.setItem(SKIPPED, JSON.stringify(next));
    } catch {
      // storage refused: the skip lasts for this page only
    }
  };
  const items = useMemo(() => (triage.data?.items ?? []).filter((r) => !skipped.includes(r.id)), [triage.data, skipped]);
  const counts = useMemo(() => {
    const m = new Map<string, { label: string; n: number }>();
    for (const r of items) m.set(r.action, { label: SHORT[r.kind] ?? r.action, n: (m.get(r.action)?.n ?? 0) + 1 });
    return [...m.entries()];
  }, [items]);
  const shown = only ? items.filter((r) => r.action === only) : items;
  const setOnly = (action: string | null) => void navigate({ to: ".", search: (s: Record<string, unknown>) => ({ ...s, action: action ?? undefined }) as never, replace: true });

  return (
    <>
      <PageHeader
        title="What to do next"
        subtitle={`One next step for each hot ${words.record.toLowerCase()}. Hot means a ${words.score.toLowerCase()} above 75.`}
      />
      {(counts.length > 1 || only) && (
        <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Filter by next step">
          <FilterPill label="All" count={items.length} selected={!only} onToggle={() => setOnly(null)} />
          {counts.map(([action, { label, n }]) => (
            <FilterPill key={action} label={label} count={n} selected={only === action} onToggle={() => setOnly(only === action ? null : action)} />
          ))}
        </div>
      )}
      {triage.isError ? (
        <ErrorState onRetry={() => void triage.refetch()} />
      ) : !triage.data ? (
        <div className="grid gap-3">
          {[0, 1, 2, 3].map((i) => (
            <Block key={i} className="h-24" />
          ))}
        </div>
      ) : shown.length === 0 ? (
        <Card className="mx-auto flex max-w-xl flex-col items-center gap-3 p-8 text-center">
          {triage.data.items.length === 0 ? (
            <>
              <p className="text-body text-ink-2">
                No hot {words.records.toLowerCase()} right now. {words.records} appear here when their {words.score.toLowerCase()} is above 75.
              </p>
              <Link to="/leads" className={buttonClass("tertiary")}>
                See all {words.records.toLowerCase()}
              </Link>
            </>
          ) : items.length === 0 ? (
            <>
              <p className="text-body text-ink-2">You skipped every {words.record.toLowerCase()} for now.</p>
              <Button variant="tertiary" onClick={() => keep([])}>
                Bring them back
              </Button>
            </>
          ) : (
            <>
              <p className="text-body text-ink-2">Nothing left under this next step.</p>
              <Button variant="tertiary" onClick={() => setOnly(null)}>
                Show all
              </Button>
            </>
          )}
        </Card>
      ) : (
        <ul className="grid gap-3">
          {shown.map((row, i) => (
            <li key={row.id}>
              <Card as="article" className="flex flex-col gap-3 p-5 md:flex-row md:items-center md:gap-5">
                <div className="flex min-w-0 items-center gap-3 md:w-72 md:shrink-0">
                  <span className="tnum shrink-0 text-small text-muted">
                    <span className="sr-only">Rank </span>#{row.n}
                  </span>
                  <span className="tnum shrink-0 rounded-lg bg-surface-3 px-2.5 py-1 text-small font-semibold text-ink">
                    <span className="sr-only">{words.score} </span>
                    {row.fit_score ?? "—"}
                  </span>
                  <LeadIcon domain={domains.get(row.id)} name={row.name} />
                  <div className="min-w-0">
                    <h2 className="text-heading font-semibold text-ink">
                      <Link to="/leads/$companyId" params={{ companyId: row.id }} className="hover:underline">
                        {row.name ?? "Not known"}
                      </Link>
                    </h2>
                    {row.kind !== "approve" && row.kind !== "linkedin" && row.kind !== "add_person" && (
                      <StatusBadge kind={KIND[row.kind] ?? "unknown"} label={row.kind === "fix_flagged" ? "Needs check" : (SHORT[row.kind] ?? row.action)} />
                    )}
                  </div>
                </div>
                <div className="min-w-0 flex-1">
                  {row.why && <p className="text-body text-ink-2">{row.why}</p>}
                  {(row.contact || row.email) && <p className="text-small text-muted">{[row.contact, row.email && `${mode === "job" ? "Address" : "Email"}: ${row.email}`].filter(Boolean).join(" · ")}</p>}
                  {(row.email_waiting || row.linkedin_ready) && (
                    <div className="mt-1 flex flex-wrap gap-1.5">
                      {row.email_waiting && <StatusBadge kind="check" label={`${mode === "job" ? "Note" : "Email"} waiting`} />}
                      {row.linkedin_ready && <StatusBadge kind="pass" label="LinkedIn ready" />}
                    </div>
                  )}
                  {row.your_plan && <p className="text-small text-muted">Your plan: {row.your_plan}</p>}
                </div>
                <div className="flex shrink-0 flex-wrap items-center gap-2">
                  <Go row={row} primary={i === 0} />
                  <Button
                    variant="tertiary"
                    onClick={() => {
                      const before = skipped;
                      keep([...skipped, row.id]);
                      toast({ message: `Skipped ${row.name ?? words.record.toLowerCase()} for now`, undo: () => keep(before) });
                    }}
                  >
                    Skip
                  </Button>
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
