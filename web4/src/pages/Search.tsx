import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import { ArrowLeft, ArrowRight, ExternalLink } from "lucide-react";
import { useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { poll, pollWhile } from "../lib/poll";
import { isViewing, useCurrent } from "../app/session";
import { ago, credits, duration, plainError, words as plain } from "../lib/format";
import { candidateVerdict, describe, discoverySource, leadStatus, runStatus, serviceName } from "../lib/status";
import { useKind, useWhen, type Kind } from "../lib/words";
import { useMode } from "../mode/ModeContext";
import { Block, Button, Card, Empty, ErrorState, PageHeader } from "../ui/core";
import { Input } from "../ui/form";
import { LeadIcon } from "../ui/LeadIcon";
import { Notice } from "../ui/Notice";
import { Tabs } from "../ui/nav";
import { StatusBadge, type StatusKind } from "../ui/badges";
import { useToast } from "../ui/overlay";
import { Details, InfoBadge, inSentence, TableWrap, Td, Th } from "./finding/common";
import { OUTCOME_LABEL, STAGES, countsOf, discoveryLine, phaseLabel, stageLabel, totalsOf } from "./finding/runs";
import { RunningSearch, useCancel } from "./finding/runs-ui";
import { useUrlParam } from "./finding/useUrlParam";
import { WhyNothingSeller } from "./finding/WhyNothingSeller";
import { CompanyPeople } from "../ui/Connections";

type Candidate = Schemas["CandidateOut"];
type RunLead = Schemas["RunLeadOut"];
type Show = "all" | "fit" | "left";
const SHOWS = ["all", "fit", "left"] as const;
const FITS = new Set(["accepted", "already_lead", "over_limit", "unresolved"]);

/** One search, in plain words: what it asked, what it found, what fit, and what it cost. Vendor detail is folded away. */
export function SearchPage() {
  const { words } = useMode();
  const kind = useKind();
  const when = useWhen();
  const { runId } = useParams({ strict: false }) as { runId: string };
  const path = { params: { path: { run_id: runId } } };
  const cancel = useCancel();
  const run = useQuery({
    queryKey: ["run", runId],
    queryFn: () => ok(client.GET("/api/runs/{run_id}", path)),
    ...pollWhile<{ status?: string }>((d) => ["queued", "running"].includes(d?.status ?? ""), false),
  });
  const live = ["queued", "running"].includes(run.data?.status ?? "");
  const polling = live ? poll.live : { refetchInterval: false as const };
  const candidates = useQuery({ queryKey: ["run-candidates", runId], queryFn: () => ok(client.GET("/api/runs/{run_id}/candidates", path)), ...polling });
  const searches = useQuery({ queryKey: ["run-searches", runId], queryFn: () => ok(client.GET("/api/runs/{run_id}/searches", path)), ...polling });
  const leads = useQuery({ queryKey: ["run-leads", runId], queryFn: () => ok(client.GET("/api/runs/{run_id}/leads", path)), ...polling, enabled: !!run.data });
  const calls = useQuery({ queryKey: ["run-calls", runId], queryFn: () => ok(client.GET("/api/runs/{run_id}/calls", path)), ...polling, enabled: !!run.data });
  const [show, setShow] = useUrlParam<Show>("show", "all", SHOWS);
  // Job seekers: why a search's companies did not become ones to work (sellers get 409, so it is not asked).
  const screening = useQuery({ queryKey: ["run-screening", runId], queryFn: () => ok(client.GET("/api/runs/{run_id}/screening", path)), enabled: kind === "job_seeker" && !live && !!run.data });

  // Sellers: the likely reasons a search added nothing (job seekers get 409, so it is asked only for sellers).
  const explanation = useQuery({ queryKey: ["run-explanation", runId], queryFn: () => ok(client.GET("/api/runs/{run_id}/explanation", path)), enabled: kind === "seller" && !live && !!run.data });

  const back = (
    <Link to="/runs" className="mb-3 inline-flex min-h-8 items-center gap-1 text-small font-semibold text-ink-2 hover:text-ink">
      <ArrowLeft className="size-4" aria-hidden /> {words.searches}
    </Link>
  );
  if (run.isError) return <>{back}<ErrorState title="We couldn't load this search" onRetry={() => void run.refetch()} /></>;
  if (!run.data)
    return (
      <>
        {back}
        <Block className="mb-6 h-12 w-72" />
        <div className="grid gap-4 sm:grid-cols-4">{[0, 1, 2, 3].map((i) => <Block key={i} className="h-24" />)}</div>
        <Block className="mt-6 h-64" />
      </>
    );

  const data = run.data;
  const totals = totalsOf(data.counts);
  const byStage = countsOf(data.counts);
  const list = candidates.data ?? [];
  const fit = list.filter((c) => FITS.has(c.verdict));
  const madeLeads = list.filter((c) => c.verdict === "accepted").length || totals.newLeads;
  const shown = show === "fit" ? fit : show === "left" ? list.filter((c) => !FITS.has(c.verdict)) : list;
  const failedRaw = (data.counts as { error?: unknown } | null)?.error;
  const sentences = [
    searches.data?.length ? `Asked ${[...new Set(searches.data.map((s) => discoverySource[s.source] ?? plain(s.source)))].join(", ")}.` : null,
    list.length ? `Looked at ${list.length} ${list.length === 1 ? words.record.toLowerCase() : words.records.toLowerCase()}; ${fit.length} fit your ${inSentence(words.criteria)}.` : null,
    discoveryLine(totals, kind),
    totals.moved ? `Then moved the ${words.records.toLowerCase()} on: ${totals.moved} steps finished${totals.failed ? `, ${totals.failed} could not continue (normal when nobody suitable or no provable address is found)` : ""}.` : null,
  ].filter(Boolean) as string[];
  const stageRows = (STAGES as readonly string[]).filter((s) => s in byStage);
  const cols = ["advanced", "held", "failed", "waiting", "deferred", "suppressed", "skipped"].filter((o) => ["advanced", "held", "failed"].includes(o) || stageRows.some((s) => (byStage[s]?.[o] ?? 0) > 0));

  return (
    <>
      {back}
      <PageHeader
        title={`Search from ${ago(data.started_at ?? data.created_at)}`}
        subtitle={
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <InfoBadge info={describe(runStatus, data.status, kind)} />
            {data.phase && <span>{phaseLabel(data.phase, kind)}</span>}
            <span>{data.started_at ? `Took ${duration(data.started_at, data.finished_at)}` : "Not started"}</span>
          </span>
        }
      />
      <div className="space-y-6">
        {live && <RunningSearch run={{ ...data }} />}
        {data.status === "failed" && (
          <Notice tone="error" title="This search stopped before it finished">
            {typeof failedRaw === "string" ? `${plainError(failedRaw).slice(0, 200)}. ` : ""}Whatever it did not reach is picked up by the next search.
          </Notice>
        )}
        {live && cancel.isError && <Notice tone="error" title="We could not stop it" />}

        <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {[
            [`${words.records} found`, candidates.isPending ? null : list.length],
            ["Fit", candidates.isPending ? null : fit.length],
            [`Became ${words.records.toLowerCase()} to work`, madeLeads],
            ["Credits used", credits(data.credits_milli, false)],
          ].map(([label, value]) => (
            <Card key={String(label)} className="p-4">
              <dt className="text-label font-semibold text-muted">{label}</dt>
              <dd className="tnum mt-1 text-stat font-semibold leading-none text-ink">{value === null ? <Block className="h-7 w-12" /> : value}</dd>
            </Card>
          ))}
        </dl>

        <Card as="section" className="p-5" aria-labelledby="did-title">
          <h2 id="did-title" className="mb-2 text-heading font-semibold text-ink">
            What it did
          </h2>
          {sentences.length ? (
            <ul className="space-y-1.5 text-body text-ink-2">{sentences.map((s) => <li key={s}>{s}</li>)}</ul>
          ) : (
            <p className="text-body text-muted">{live ? "Nothing has finished yet." : "Nothing was due, so nothing moved."}</p>
          )}
          <p className="mt-3 text-small text-muted">
            Credits are charged only for {words.records.toLowerCase()} that pass. Reused answers cost nothing.{" "}
            <Link to="/settings" search={{ tab: "plan" } as never} className="font-semibold text-primary-on-soft underline">
              See where your credits went
            </Link>
          </p>
        </Card>

        {kind === "job_seeker" && !live && madeLeads === 0 && (data.params as { mode?: string } | null)?.mode !== "manual" && screening.data && <WhyNothing screening={screening.data} />}

        {kind === "seller" && !live && madeLeads === 0 && (data.params as { mode?: string } | null)?.mode !== "manual" && explanation.data && <WhyNothingSeller explanation={explanation.data} />}

        <AskedCard params={data.params} />

        <section aria-labelledby="found-title">
          <h2 id="found-title" className="mb-3 text-heading font-semibold text-ink">
            {words.records} it found
          </h2>
          {candidates.isError ? (
            <ErrorState onRetry={() => void candidates.refetch()} />
          ) : candidates.isPending ? (
            <Block className="h-48" />
          ) : list.length === 0 ? (
            <Empty title={live ? "Nothing yet" : `No ${words.records.toLowerCase()} were found`}>{live ? "They appear here as each one is checked." : `Add more to your ${inSentence(words.criteria)} and search again.`}</Empty>
          ) : (
            <>
              <Tabs
                label="Show"
                value={show}
                onChange={setShow}
                tabs={[
                  { value: "all", label: "All", count: list.length },
                  { value: "fit", label: "Fit", count: fit.length },
                  { value: "left", label: "Did not fit", count: list.length - fit.length },
                ]}
              />
              <ul className="mt-3 space-y-3">
                {shown.length === 0 && <li className="text-small text-muted">None in this view.</li>}
                {shown.map((c) => (
                  <CandidateCard key={c.id} candidate={c} runId={runId} />
                ))}
              </ul>
            </>
          )}
        </section>

        <TouchedLeads leads={leads} live={live} />

        {(searches.data?.length ?? 0) > 0 && (
          <Details label="Where it looked">
            <ul className="divide-y divide-line">
              {searches.data!.map((q, i) => (
                <li key={i} className="py-2 text-small">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="min-w-0">
                      <span className="mr-2 font-semibold text-muted">{discoverySource[q.source] ?? plain(q.source)}</span>
                      {q.query}
                      {q.angle && <span className="text-muted"> · {q.angle}</span>}
                    </span>
                    <span className="tnum text-muted">{q.found} found</span>
                  </div>
                  {q.pages.length > 0 && (
                    <ul className="mt-1 flex flex-wrap gap-x-3 gap-y-1">
                      {q.pages.map((url) => (
                        <li key={url} className="min-w-0">
                          <a href={url} target="_blank" rel="noopener noreferrer" className="inline-flex max-w-72 items-center gap-1 truncate text-primary-on-soft hover:underline">
                            <span className="truncate">{hostOf(url)}</span> <ExternalLink className="size-3 shrink-0" aria-hidden />
                            <span className="sr-only"> (opens in a new tab)</span>
                          </a>
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              ))}
            </ul>
          </Details>
        )}

        <Details label="Details">
          <div className="space-y-5">
            <div>
              <div className="mb-2 text-small font-semibold text-ink-2">Step by step</div>
              {stageRows.length === 0 ? (
                <p className="text-small text-muted">No step has finished.</p>
              ) : (
                <TableWrap>
                  <thead>
                    <tr>
                      <Th>Step</Th>
                      {cols.map((o) => <Th key={o} right>{OUTCOME_LABEL[o] ?? o}</Th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {stageRows.map((s) => (
                      <tr key={s}>
                        <Td>{stageLabel(s, kind) ?? plain(s)}</Td>
                        {cols.map((o) => <Td key={o} right>{byStage[s]?.[o] ?? 0}</Td>)}
                      </tr>
                    ))}
                  </tbody>
                </TableWrap>
              )}
            </div>
            {/* Vendor calls are staff's to see: the server sends a customer none, so nothing shows. */}
            {(calls.data?.length ?? 0) > 0 && (
            <div>
              <div className="mb-2 text-small font-semibold text-ink-2">Services it called</div>
              {(
                <TableWrap>
                  <thead>
                    <tr>
                      <Th>Service</Th><Th>For</Th><Th right>Calls</Th><Th right>Reused</Th><Th right>Errors</Th><Th right>Credits</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {calls.data!.map((c) => (
                      <tr key={`${c.provider}:${c.operation}`}>
                        <Td>{serviceName(c.provider)}</Td><Td>{plain(c.operation)}</Td><Td right>{c.calls}</Td><Td right>{c.reused}</Td><Td right>{c.errors}</Td><Td right>{credits(c.credits_milli, false)}</Td>
                      </tr>
                    ))}
                    <tr className="font-semibold">
                      <Td>Total</Td>
                      <Td />
                      <Td right>{calls.data!.reduce((n, c) => n + c.calls, 0)}</Td>
                      <Td right>{calls.data!.reduce((n, c) => n + c.reused, 0)}</Td>
                      <Td right>{calls.data!.reduce((n, c) => n + c.errors, 0)}</Td>
                      <Td right>{credits(calls.data!.reduce((n, c) => n + c.credits_milli, 0), false)}</Td>
                    </tr>
                  </tbody>
                </TableWrap>
              )}
            </div>
            )}
            <p className="text-small text-muted">
              Started {when(data.started_at) || "not yet"}
              {data.finished_at ? ` · finished ${when(data.finished_at)}` : ""} · search id <span className="font-mono">{data.id}</span>
            </p>
          </div>
        </Details>
      </div>
    </>
  );
}

/** One company the search found: why it fit or did not, and, when it was left out, a way to add it anyway. */
function CandidateCard({ candidate: c, runId }: { candidate: Candidate; runId: string }) {
  const { words } = useMode();
  const kind = useKind();
  const queryClient = useQueryClient();
  const toast = useToast();
  const [domain, setDomain] = useState("");
  const readOnly = isViewing(useCurrent().workspace);
  const promote = useMutation({
    mutationFn: () => ok(client.POST("/api/candidates/{candidate_id}/promote", { params: { path: { candidate_id: c.id } }, body: { domain: domain.trim() || null } })),
    onSuccess: () => {
      toast({ message: `${c.name} added.` });
      void queryClient.invalidateQueries({ queryKey: ["run-candidates", runId] });
    },
    onError: () => toast({ tone: "error", message: `We could not add ${c.name}. Check the website and try again.` }),
  });
  const can = c.verdict !== "accepted" && c.verdict !== "already_lead";
  return (
    <li>
      <Card className="flex flex-wrap items-start gap-3 p-4">
        <LeadIcon domain={c.domain} name={c.name} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            {c.company_id ? (
              <Link to="/leads/$companyId" params={{ companyId: c.company_id }} className="text-body font-semibold text-ink underline decoration-line-strong underline-offset-2">
                {c.name}
              </Link>
            ) : (
              <span className="text-body font-semibold text-ink">{c.name}</span>
            )}
            <InfoBadge info={describe(candidateVerdict, c.verdict, kind)} />
          </div>
          {c.domain && <div className="text-small text-muted">{c.domain}</div>}
          {(c.reason || c.evidence || c.description) && <p className="mt-1 line-clamp-2 text-small text-ink-2">{c.reason || c.evidence || c.description}</p>}
          {/* Where a company was read is staff's to see: the server sends no sources to a customer. */}
          {c.sources.length > 0 && (
            <p className="mt-1 text-label text-muted">
              Found in {c.sources.map((s) => discoverySource[s] ?? plain(s)).join(", ")}
              {c.source_urls.slice(0, 2).map((url) => (
                <a key={url} href={url} target="_blank" rel="noopener noreferrer" className="ml-2 inline-flex items-center gap-0.5 text-primary-on-soft hover:underline">
                  {hostOf(url)} <ExternalLink className="size-3" aria-hidden />
                  <span className="sr-only"> (opens in a new tab)</span>
                </a>
              ))}
            </p>
          )}
          {c.lead_status && (
            <p className="mt-0.5 text-label text-ink-2">
              {words.record} now: {describe(leadStatus, c.lead_status, kind).label}
              {c.lead_fit != null ? `, fit ${c.lead_fit} after research` : ""}
            </p>
          )}
          {/* Its people, each with their email and LinkedIn message: read only when opened. */}
          {c.company_id && <CompanyPeople companyId={c.company_id} companyName={c.name} className="mt-1" />}
        </div>
        <div className="text-right">
          <div className="text-label font-semibold text-muted">{words.score}</div>
          <div className="tnum text-stat leading-none font-semibold text-ink">{c.screen_score ?? "—"}</div>
        </div>
        {can && (
          <div className="flex w-full flex-wrap items-center justify-end gap-2">
            {readOnly && <span className="text-small text-muted">Read-only access</span>}
            {!c.domain && <Input disabled={readOnly} value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="website.com" aria-label={`${c.name}'s website`} className="max-w-48" />}
            <Button size="sm" variant="secondary" busy={promote.isPending} disabled={readOnly || (!c.domain && !domain.trim())} onClick={() => promote.mutate()}>
              Add {words.record.toLowerCase()}
            </Button>
          </div>
        )}
      </Card>
    </li>
  );
}

/** What the person (or the automatic schedule) asked this search to do, in plain words. */
function AskedCard({ params }: { params: Schemas["RunOut"]["params"] }) {
  const { words } = useMode();
  const p = (params ?? {}) as Record<string, unknown>;
  const records = words.records.toLowerCase();
  const n = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? v : null);
  const mode = typeof p.mode === "string" ? p.mode : null;
  const discover = n(p.discover);
  const limit = n(p.limit);
  const places = Array.isArray(p.places) ? p.places.map(String).filter(Boolean) : [];
  const only = Array.isArray(p.only) ? p.only.length : 0;
  const finds = mode === "discovery" || mode === "mixed";
  const works = mode === "manual" || mode === "mixed";
  const rows: [string, string][] = [
    ["What to do", mode === "manual" ? `Work on the ${records} you already have` : mode === "discovery" ? `Find new ${records} only` : mode === "mixed" ? `Find new ${records}, then work on them` : "Not known"],
    ...(finds ? ([["How many new", discover !== null ? `Up to ${discover}` : "Not known"]] as [string, string][]) : []),
    ...(works ? ([["How many to work on", only ? `Only the ${only} you picked` : limit !== null ? `Up to ${limit} that were due` : "Not known"]] as [string, string][]) : []),
    ...(finds ? ([["Where to look", places.length ? places.join(", ") : "Your usual places"]] as [string, string][]) : []),
    [words.criteria, typeof p.campaign === "string" && p.campaign ? p.campaign : "The active one"],
    ["Started by", p.automatic === true ? "The automatic schedule" : "You"],
  ];
  return (
    <Card as="section" className="p-5" aria-labelledby="asked-title">
      <h2 id="asked-title" className="mb-3 text-heading font-semibold text-ink">
        What it was asked
      </h2>
      {params === null ? (
        <p className="text-body text-muted">Not known. This search did not keep what it was asked.</p>
      ) : (
        <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
          {rows.map(([label, value]) => (
            <div key={label} className="min-w-0">
              <dt className="text-label font-semibold text-muted">{label}</dt>
              <dd className="mt-0.5 text-body text-ink">{value}</dd>
            </div>
          ))}
        </dl>
      )}
    </Card>
  );
}

const TOUCH: Record<string, { kind: StatusKind; label: string }> = {
  moved: { kind: "pass", label: "Moved on" },
  held: { kind: "check", label: "Held" },
  failed: { kind: "fail", label: "Could not continue" },
  deferred: { kind: "unknown", label: "Will retry" },
};
const TOUCH_ORDER = ["held", "failed", "moved", "deferred"];
const stepWord = (status: string | null, kind?: Kind) => (status ? describe(leadStatus, status, kind).label : "Added");

/** Every record the search moved, held, failed or put off: where it went, and where it is now. */
function TouchedLeads({ leads, live }: { leads: ReturnType<typeof useQuery<RunLead[]>>; live: boolean }) {
  const { words } = useMode();
  const kind = useKind();
  const records = words.records.toLowerCase();
  return (
    <section aria-labelledby="touched-title">
      <h2 id="touched-title" className="mb-1 text-heading font-semibold text-ink">
        {words.records} this search touched
      </h2>
      <p className="mb-3 text-small text-muted">What it did to each one. Open one to see all of its history.</p>
      {leads.isError ? (
        <ErrorState title={`We couldn't load the ${records} it touched`} onRetry={() => void leads.refetch()} />
      ) : leads.isPending ? (
        <Block className="h-48" />
      ) : leads.data.length === 0 ? (
        <Empty title={live ? "Nothing yet" : `It did not move any ${records}`}>{live ? "They appear here as each step finishes." : `Nothing was due. ${words.records} that are waiting on you or on a retry are picked up by a later search.`}</Empty>
      ) : (
        <Card className="overflow-hidden p-0">
          <TableWrap>
            <thead>
              <tr>
                <Th>{words.record}</Th>
                <Th>What it did</Th>
                <Th>Steps</Th>
                <Th>Now</Th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {[...leads.data]
                .sort((a, b) => TOUCH_ORDER.indexOf(a.outcome) - TOUCH_ORDER.indexOf(b.outcome))
                .map((lead) => {
                  const touch = TOUCH[lead.outcome] ?? TOUCH.moved!;
                  return (
                    <tr key={lead.company_id} className="hover:bg-surface-2">
                      <Td>
                        <div className="flex items-start gap-3">
                          <LeadIcon domain={lead.domain} name={lead.name} />
                          <div className="min-w-0">
                            <Link to="/leads/$companyId" params={{ companyId: lead.company_id }} className="font-semibold text-ink underline decoration-line-strong underline-offset-2 hover:decoration-ink">
                              {lead.name ?? lead.domain}
                            </Link>
                            {lead.name && <div className="text-label text-muted">{lead.domain}</div>}
                            <CompanyPeople companyId={lead.company_id} companyName={lead.name ?? lead.domain} />
                          </div>
                        </div>
                      </Td>
                      <Td>
                        <StatusBadge kind={touch.kind} label={touch.label} />
                      </Td>
                      <Td>
                        <ol className="space-y-1">
                          {lead.steps.map((step, i) => (
                            <li key={i} className="flex flex-wrap items-center gap-1 text-ink-2">
                              {step.kind === "deferred" ? (
                                <span className="text-muted">Put off until later</span>
                              ) : (
                                <>
                                  <span>{stepWord(step.from_status, kind)}</span>
                                  <ArrowRight className="size-3 text-muted" aria-label="to" />
                                  <span className="font-semibold text-ink">{stepWord(step.to_status, kind)}</span>
                                </>
                              )}
                              {step.detail && <span className="text-muted">· {plainError(step.detail).slice(0, 140)}</span>}
                            </li>
                          ))}
                        </ol>
                      </Td>
                      <Td>
                        <InfoBadge info={describe(leadStatus, lead.status, kind)} />
                      </Td>
                    </tr>
                  );
                })}
            </tbody>
          </TableWrap>
        </Card>
      )}
    </section>
  );
}

const hostOf = (url: string): string => {
  try {
    return new URL(url).host.replace(/^www\./, "");
  } catch {
    return url;
  }
};

const LEFT_OUT: Record<string, string> = {
  not_a_fit: "did not fit your target profile",
  already_known: "were already in your list",
  no_website: "had no website we could find",
  over_limit: "were over this search's limit",
  not_judged: "were not judged yet",
};

/** A job seeker's search that added nothing: how many it looked at and why each group was left out. */
function WhyNothing({ screening }: { screening: Schemas["RunScreeningOut"] }) {
  const reasons = Object.entries(screening.left_out).filter(([, n]) => n > 0);
  return (
    <Notice tone="info" title={screening.looked_at ? `Looked at ${screening.looked_at}, added none` : "It found no companies to look at"}>
      {reasons.length > 0 ? (
        <ul className="mt-1 space-y-0.5">
          {reasons.map(([key, n]) => (
            <li key={key}>
              {n} {LEFT_OUT[key] ?? plain(key)}
            </li>
          ))}
        </ul>
      ) : (
        "Add more to your target profile, or look in more places, and search again."
      )}
    </Notice>
  );
}
