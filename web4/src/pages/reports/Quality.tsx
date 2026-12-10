/** Fit scores, what was not added or is held, the writing, and what came of it. */
import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { client, ok, type Schemas } from "../../api/client";
import { percent } from "../../lib/format";
import { outcomeLabel, outcomesFor } from "../../lib/outcome";
import { candidateVerdict, describe, describeHold } from "../../lib/status";
import type { Kind } from "../../lib/words";
import { count } from "../../mode/dictionary";
import { useMode } from "../../mode/ModeContext";
import { buttonClass } from "../../ui/core";
import { FitChart } from "./charts";
import { Loaded, Panel } from "./parts";
import { periodName } from "./period";

const LINK = "font-semibold text-ink underline underline-offset-4 hover:text-primary";

export function FitPanel() {
  const { words } = useMode();
  const records = words.records.toLowerCase();
  const fit = useQuery({ queryKey: ["report-fit"], queryFn: () => ok(client.GET("/api/reports/fit")) });
  const campaign = fit.data?.campaign_id;
  const minimum = fit.data?.min_fit_score ?? null;
  // The bands are ten wide, so "below the minimum" is counted exactly: scored minus those at or above it.
  const atOrAbove = useQuery({
    queryKey: ["report-fit-above", campaign, minimum],
    enabled: Boolean(campaign) && minimum !== null,
    queryFn: () => ok(client.GET("/api/companies", { params: { query: { campaign_id: campaign, min_fit: minimum, limit: 1 } } })).then((r) => r.total),
  });
  return (
    <Panel title="Fit scores" aside={fit.data && `All time · ${fit.data.campaign ?? `all ${records}`}`}>
      <Loaded query={fit} tall>
        {(d) => {
          if (d.scored === 0) return <p className="text-body text-muted">Nothing scored yet. This fills in once research has run.</p>;
          const below = atOrAbove.data === undefined ? null : Math.max(0, d.scored - atOrAbove.data);
          return (
            <>
              <FitChart bands={d.bands} minimum={d.min_fit_score} records={records} />
              <div className="mt-4 flex flex-wrap items-baseline gap-x-3 gap-y-1 text-body text-ink-2">
                {below !== null && (
                  <span>
                    {count(below, words.record.toLowerCase(), records)} scored below your minimum.
                  </span>
                )}
                {below !== null && below > 0 && (
                  <Link to="/leads" search={{ tab: "stopped" }} className={LINK}>
                    See stopped {records}
                  </Link>
                )}
                {d.unscored > 0 && <span className="text-small text-muted">{d.unscored} not scored yet.</span>}
              </div>
            </>
          );
        }}
      </Loaded>
    </Panel>
  );
}

function CountList({ rows }: { rows: { key: string; label: string; n: number }[] }) {
  return (
    <ul className="divide-y divide-line">
      {rows.map((row) => (
        <li key={row.key} className="flex items-baseline justify-between gap-3 py-2.5 first:pt-0">
          <span className="min-w-0 text-body text-ink-2">{row.label}</span>
          <span className="tnum text-body font-semibold text-ink">{row.n}</span>
        </li>
      ))}
    </ul>
  );
}

export function NotAddedPanel({
  funnel,
  quality,
  days,
  kind,
}: {
  funnel: UseQueryResult<Schemas["FunnelOut"]>;
  quality: UseQueryResult<Schemas["QualityOut"]>;
  days: number;
  kind?: Kind;
}) {
  const { words, mode } = useMode();
  const records = words.records.toLowerCase();
  const holds = Object.entries(quality.data?.holds ?? {})
    .sort((a, b) => b[1] - a[1])
    .map(([reason, n]) => ({ key: reason, label: describeHold(reason, kind).label, n }));
  return (
    <Panel title={`Why ${records} were not added`} aside={periodName(days)}>
      <Loaded query={funnel} tall>
        {(d) => {
          const out = Object.entries(d.verdicts)
            .filter(([verdict]) => verdict !== "accepted")
            .sort((a, b) => b[1] - a[1])
            .map(([verdict, n]) => ({ key: verdict, label: describe(candidateVerdict, verdict, kind).label, n }));
          return out.length ? <CountList rows={out} /> : <p className="text-body text-muted">Everything found in this period was added, or nothing was found.</p>;
        }}
      </Loaded>
      {holds.length > 0 && (
        <div className="mt-5">
          <h3 className="mb-2 text-body font-semibold text-ink">On hold now, from any time</h3>
          <CountList rows={holds} />
        </div>
      )}
      <p className="mt-4 text-small text-muted">
        Many that do not fit usually means your {mode === "customer" ? words.criteria : words.criteria.toLowerCase()} is too loose.{" "}
        <Link to="/campaigns" className={LINK}>
          Edit it
        </Link>
      </p>
    </Panel>
  );
}

export function WritingPanel({ query, days }: { query: UseQueryResult<Schemas["WritingQualityOut"]>; days: number }) {
  const { words } = useMode();
  const messages = words.messages.toLowerCase();
  return (
    <Panel title="Writing quality" aside={periodName(days)}>
      <Loaded query={query}>
        {(w) =>
          w.drafts === 0 ? (
            <p className="text-body text-muted">No {messages} written in this period.</p>
          ) : (
            <>
              <dl className="divide-y divide-line">
                {[
                  { label: "Flagged by the writing checks", share: w.flagged_rate, detail: `${w.flagged} of ${count(w.drafts, words.message.toLowerCase(), messages)}` },
                  { label: "Right first time", share: w.first_try_rate, detail: `${w.first_try} of ${w.measured}` },
                ].map((row) => (
                  <div key={row.label} className="flex items-center justify-between gap-3 py-3 first:pt-0">
                    <dt className="min-w-0 text-body text-ink-2">
                      {row.label}
                      <span className="tnum block text-small text-muted">{row.detail}</span>
                    </dt>
                    <dd className="tnum text-title font-semibold text-ink">{percent(row.share)}</dd>
                  </div>
                ))}
              </dl>
              {w.measured < w.drafts && <p className="mt-2 text-small text-muted">Right first time leaves out {messages} written before this was tracked.</p>}
              {w.flagged > 0 && (
                <Link to="/review" className={buttonClass("secondary", "sm", "mt-3")}>
                  Open {words.toApprove}
                </Link>
              )}
            </>
          )
        }
      </Loaded>
    </Panel>
  );
}

/** What came of the contacted accounts or companies. Each box opens its records. */
export function OutcomesPanel({ outcomes }: { outcomes: Schemas["OutcomeCountsOut"] }) {
  const { words, mode } = useMode();
  const { contacted, waiting } = outcomes;
  const records = words.records.toLowerCase();
  return (
    <Panel title="What came of it" aside={contacted ? `All time · ${count(contacted, words.record.toLowerCase(), records)} contacted` : "All time"}>
      {!contacted ? (
        <p className="text-body text-muted">
          No {words.record.toLowerCase()} contacted yet. Send a note or a LinkedIn message, then record what came of it on the {words.record.toLowerCase()}'s page.
        </p>
      ) : (
        <>
          <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
            {[...outcomesFor(mode).map((o) => ({ filter: o as string, label: outcomeLabel(mode, o), n: outcomes[o] ?? 0 })), { filter: "none", label: "Still waiting", n: waiting }].map((row) => (
              <li key={row.filter}>
                <Link to="/leads" search={{ outcome: row.filter }} className="flex h-full items-center justify-between gap-3 rounded-xl border border-line bg-surface-2 px-4 py-3 hover:border-primary-line hover:bg-surface-3">
                  <span className="text-body text-ink-2">{row.label}</span>
                  <span className="tnum text-title font-semibold text-ink">{row.n}</span>
                </Link>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-small text-muted">Your own records. Choose one to see its {records}.</p>
        </>
      )}
    </Panel>
  );
}
