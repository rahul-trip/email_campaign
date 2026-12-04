import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import { Card, Label, PageHeader, Problem, Sections, Segmented, Skeleton, Stat, Table, Td, Th, buttonClass } from "../ui/compat";
import { percent, credits } from "../lib/format";
import { callOutcome, candidateVerdict, describe, describeHold, discoverySource, leadOutcome, serviceName } from "../lib/status";
import { OUTCOMES, OUTCOME_LABELS } from "../lib/outcome";
import { useKind, useSay, wordsFor } from "../lib/words";
import { BudgetMeter, ProviderBars } from "../components/Charts";
import { ReportsGuide } from "./SeekerGuides";
import { WritingQualityCard } from "../ui/WritingQuality";

export function ReportsPage() {
  const kind = useKind();
  const say = useSay();
  const [days, setDays] = useState(30);
  const cost = useQuery({ queryKey: ["cost", days], queryFn: () => ok(client.GET("/api/reports/cost", { params: { query: { days } } })) });
  const quality = useQuery({ queryKey: ["quality"], queryFn: () => ok(client.GET("/api/reports/quality")) });
  const funnel = useQuery({ queryKey: ["funnel", days], queryFn: () => ok(client.GET("/api/reports/funnel", { params: { query: { days } } })) });
  const writing = useQuery({ queryKey: ["report-writing"], queryFn: () => ok(client.GET("/api/reports/writing")) });
  const sources = useQuery({ queryKey: ["report-sources"], queryFn: () => ok(client.GET("/api/reports/sources")) });
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")) });
  // The budget per lead is whole AI credits; the figures it is set against are thousandths.
  const budget = settings.data?.budget_per_prospect_credits as number | null | undefined;
  const ceiling = budget == null ? budget : budget * 1000;
  const c = cost.data;
  const q = quality.data;
  const outcomes = c?.outcomes ?? {};
  const calls = Object.values(outcomes).reduce((sum, n) => sum + n, 0);
  const holds = Object.entries(q?.holds ?? {}).sort((a, b) => b[1] - a[1]);
  const widestHold = Math.max(1, ...holds.map(([, n]) => n));

  return (
    <Sections>
        <PageHeader
          title="Reports"
          subtitle={say("Are the emails good enough to send unedited, and does each prospect stay within its AI-credit budget?", "How good the notes are as first written, and what each company used in AI credits.")}
          actions={
            <Segmented
              label="Period for AI credits"
              value={days}
              onChange={setDays}
              options={[
                [7, "7 days"],
                [30, "30 days"],
                [90, "90 days"],
                [365, "1 year"],
              ]}
            />
          }
        />
        <ReportsGuide quality={q} />
        <Problem error={cost.error ?? quality.error ?? writing.error} className="mb-4" />

        {kind === "job_seeker" && q?.outcomes && <OutcomesCard outcomes={q.outcomes} />}

        <Label className="mb-2">Quality, since the start</Label>
        <div data-tour="reports-quality" className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
          <Stat label="Sent without an edit" value={percent(q?.unedited_share)} hint={q ? `${q.unedited} of ${q.sent} sent · target 80%` : undefined} tone={q?.unedited_share != null ? (q.unedited_share >= 0.8 ? "good" : "attention") : undefined} />
          <Stat label="Flagged by the checks" value={percent(q?.flag_rate)} hint={q ? `${q.flagged} of ${q.written} written` : undefined} />
          <Stat label={say("Catch-all addresses", "Servers that accept every address")} value={percent(q?.catch_all_share)} hint={say("Servers that accept any address", "An address there is harder to prove")} />
          <Stat label="Companies" value={q?.companies ?? "–"} hint={q ? `${q.written} ${say("emails", "notes")} written` : undefined} />
        </div>

        <WritingQualityCard
          tour="reports-writing"
          className="mb-6"
          data={writing.data}
          pending={writing.isPending}
          noun={say("drafts", "notes")}
          action={
            <Link to="/review" className="font-semibold text-primary hover:underline">
              Check the flagged {say("drafts", "notes")} in {wordsFor(kind).review}
            </Link>
          }
        />

        <div className="mb-6 flex items-center justify-between">
          <Label>AI credits, last {days === 365 ? "year" : `${days} days`}</Label>
        </div>
        <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
          <Stat label="Total" value={credits(c?.total)} hint={c ? `${c.paid_calls} paid calls` : undefined} />
          <Stat label={say("Per prospect", "Per company")} value={c?.per_prospect != null ? credits(c.per_prospect) : "–"} hint={ceiling == null ? "No budget set" : `Budget ${credits(ceiling)}`} tone="primary" />
          <Stat label={say("Prospects", "Companies worked on")} value={c?.prospects ?? "–"} hint="Companies that used any AI credits" />
          <Stat label="Answered from cache" value={calls ? percent((outcomes.cache_hit ?? 0) / calls) : "–"} hint={`${outcomes.cache_hit ?? 0} calls reused, using no credits`} tone={outcomes.cache_hit ? "good" : undefined} />
        </div>

        <div className="grid grid-cols-1 items-stretch gap-4 lg:grid-cols-2">
          <Card title={say("AI credits by vendor", "AI credits by service")}>
            {cost.isPending ? (
              <Skeleton />
            ) : (
              <>
                {ceiling != null && ceiling > 0 && c?.per_prospect != null && (
                  <div className="mb-4 grid grid-cols-2">
                    <BudgetMeter spent={c.per_prospect} ceiling={ceiling} />
                  </div>
                )}
                <ProviderBars byProvider={c?.by_provider ?? {}} calls={c?.calls_by_provider ?? {}} total={c?.total ?? 0} />
              </>
            )}
          </Card>

          <Card title={say("Where leads are held", "Where companies are held")} subtitle={say("Many catch-all holds mean slow or costly addresses; many company-type holds mean a Companies House key would help.", "The reasons companies wait, and how many wait for each.")}>
            {quality.isPending ? (
              <Skeleton />
            ) : holds.length === 0 ? (
              <p className="text-small text-muted">{say("No lead is held.", "No company is held.")}</p>
            ) : (
              <ul className="space-y-2">
                {holds.map(([reason, n]) => (
                  <li key={reason}>
                    <div className="flex justify-between text-small">
                      <span>{describeHold(reason, kind).label}</span>
                      <span className="tnum font-semibold">{n}</span>
                    </div>
                    <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-surface-3">
                      <div className="h-full bg-attention" style={{ width: `${(n / widestHold) * 100}%` }} />
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card collapsible defaultOpen title={say("AI credits per vendor", "AI credits per service")} subtitle={say("What each vendor's calls use per call, and the outcome of every call.", "What each service uses per call, and the outcome of every call.")} className="lg:col-span-2 p-0">
            {cost.isPending ? (
              <div className="p-4">
                <Skeleton />
              </div>
            ) : (
              <Table>
                <thead>
                  <tr>
                    <Th>{say("Vendor", "Service")}</Th>
                    <Th className="text-right">Calls</Th>
                    <Th className="text-right">AI credits</Th>
                    <Th className="text-right">Average per call</Th>
                    <Th className="text-right">Share</Th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(c?.calls_by_provider ?? {})
                    .sort((a, b) => (c?.by_provider?.[b[0]] ?? 0) - (c?.by_provider?.[a[0]] ?? 0))
                    .map(([vendor, n]) => {
                      const spent = c?.by_provider?.[vendor] ?? 0;
                      return (
                        <tr key={vendor}>
                          <Td className="font-medium">{say(vendor, serviceName(vendor))}</Td>
                          <Td className="tnum text-right text-small">{n}</Td>
                          <Td className="tnum text-right text-small">{credits(spent)}</Td>
                          <Td className="tnum text-right text-small">{n ? credits(spent / n) : "–"}</Td>
                          <Td className="tnum text-right text-small">{c?.total ? percent(spent / c.total) : "–"}</Td>
                        </tr>
                      );
                    })}
                </tbody>
              </Table>
            )}
            {calls > 0 && (
              <div className="flex flex-wrap gap-3 border-t border-line p-3">
                {Object.entries(outcomes).map(([outcome, n]) => (
                  <span key={outcome} className="inline-flex items-center gap-1.5">
                    <StatusBadge status={describe(callOutcome, outcome)} />
                    <span className="tnum text-small">{n}</span>
                  </span>
                ))}
              </div>
            )}
          </Card>

          <Card
            tour="reports-funnel"
            title="From a company found to a draft"
            subtitle={`Last ${days === 365 ? "year" : `${days} days`}: what discovery named and what became of it, where the ${say("leads", "companies")} added are now, and how often each ${say("vendor", "service")} failed.`}
            className="lg:col-span-2 p-0"
          >
            {funnel.isPending ? (
              <div className="p-4">
                <Skeleton />
              </div>
            ) : !funnel.data || (funnel.data.named === 0 && funnel.data.leads === 0) ? (
              <p className="p-4 text-small text-muted">Nothing in this period yet.</p>
            ) : (
              <div className="grid gap-4 p-4 md:grid-cols-3">
                <div>
                  <Label className="mb-2">Companies named: {funnel.data.named}</Label>
                  <p className="mb-2 text-small text-muted">
                    {percent(funnel.data.judged_share)} read by the model · {percent(funnel.data.lead_share)} {say("became leads", "added")}
                  </p>
                  <ul className="space-y-1 text-body">
                    {Object.entries(funnel.data.verdicts)
                      .sort((a, b) => b[1] - a[1])
                      .map(([verdict, n]) => (
                        <li key={verdict} className="flex justify-between gap-2">
                          <span>{describe(candidateVerdict, verdict, kind).label}</span>
                          <span className="tnum text-small">{n}</span>
                        </li>
                      ))}
                  </ul>
                </div>
                <div>
                  <Label className="mb-2">{say("Leads", "Companies")} added: {funnel.data.leads}</Label>
                  <p className="mb-2 text-small text-muted">Where they are now</p>
                  <ul className="space-y-1 text-body">
                    {Object.entries(funnel.data.outcomes).map(([key, n]) => (
                      <li key={key} className="flex justify-between gap-2">
                        <span>{leadOutcome(key, kind)}</span>
                        <span className="tnum text-small">{n}</span>
                      </li>
                    ))}
                  </ul>
                </div>
                <div>
                  <Label className="mb-2">{say("Vendors that failed", "Services that failed")}</Label>
                  <p className="mb-2 text-small text-muted">{say("Calls that reached the vendor", "Calls that reached the service")}</p>
                  <ul className="space-y-1 text-body">
                    {funnel.data.vendors.map((v) => (
                      <li key={v.provider} className="flex justify-between gap-2">
                        <span>{say(v.provider, serviceName(v.provider))}</span>
                        <span className={`tnum text-small ${v.error_rate >= 0.25 ? "text-error" : ""}`}>
                          {v.errors} of {v.calls} ({percent(v.error_rate)})
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            )}
          </Card>

          <Card
            tour="reports-sources"
            title={say("Where good leads come from", "Where good matches come from")}
            subtitle={`Over the last ${sources.data?.[0]?.days ?? 90} days: the companies each discovery source named, how many ${say("became leads", "were added")}, and how many of those passed the fit check. Discovery asks the best sources first, and for more.`}
            className="lg:col-span-2 p-0"
          >
            {sources.isPending ? (
              <div className="p-4">
                <Skeleton />
              </div>
            ) : !sources.data?.length ? (
              <p className="p-4 text-small text-muted">Nothing yet: this fills in once discovery has run.</p>
            ) : (
              <Table>
                <thead>
                  <tr>
                    <Th>Source</Th>
                    <Th className="text-right">Companies named</Th>
                    <Th className="text-right">{say("Became leads", "Added")}</Th>
                    <Th className="text-right">Passed the fit check</Th>
                    <Th className="text-right">Of those named</Th>
                  </tr>
                </thead>
                <tbody>
                  {sources.data.map((row) => (
                    <tr key={row.source}>
                      <Td className="font-medium">{discoverySource[row.source] ?? row.source}</Td>
                      <Td className="tnum text-right text-small">{row.found}</Td>
                      <Td className="tnum text-right text-small">{row.leads}</Td>
                      <Td className="tnum text-right text-small">{row.qualified}</Td>
                      <Td className="tnum text-right text-small">{percent(row.rate)}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )}
          </Card>
        </div>
    </Sections>
  );
}

/** A job seeker's: what came of the companies they contacted, as counts. Each row opens its companies. */
function OutcomesCard({ outcomes }: { outcomes: NonNullable<Schemas["QualityOut"]["outcomes"]> }) {
  const { contacted, waiting } = outcomes;
  const rows = [...OUTCOMES.map((o) => ({ filter: o as string, label: OUTCOME_LABELS[o], n: outcomes[o], bar: "bg-primary" })), { filter: "none", label: "Still waiting", n: waiting, bar: "bg-stopped-dot" }];
  return (
    <div data-testid="report-outcomes" className="mb-6">
      <Card
        title="What came of it"
        subtitle={!contacted ? undefined : waiting === contacted ? "No answer recorded yet. When one comes, open the company and tap it." : "What you recorded, since the start."}
        actions={
          contacted ? (
            <span className="text-small text-muted">
              <span className="tnum text-heading font-semibold text-ink">{contacted}</span> {contacted === 1 ? "company" : "companies"} contacted
            </span>
          ) : undefined
        }
      >
        {!contacted ? (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-body text-muted">No company contacted yet. Send a note or a LinkedIn message, then tap what came of it on the company&apos;s page.</p>
            <Link to="/leads" className={buttonClass("secondary", "sm")}>
              Open companies
            </Link>
          </div>
        ) : (
          <ul className="grid gap-x-6 gap-y-1 sm:grid-cols-2 xl:grid-cols-5">
            {rows.map((row) => (
              <li key={row.filter}>
                <Link to="/leads" search={{ outcome: row.filter }} className="block rounded-md py-1.5 hover:text-primary">
                  <span className="flex justify-between text-small">
                    <span>{row.label}</span>
                    <span className="tnum font-semibold">{row.n}</span>
                  </span>
                  <span aria-hidden className="mt-1 block h-1.5 overflow-hidden rounded-full bg-surface-3">
                    <span className={`block h-full ${row.bar}`} style={{ width: `${(row.n / contacted) * 100}%` }} />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
