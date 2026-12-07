import { useQuery } from "@tanstack/react-query";
import { useSearch } from "@tanstack/react-router";
import { AlertTriangle, ChevronDown } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { credits, moment } from "../../lib/format";
import { journeyStage, serviceName } from "../../lib/status";
import { useKind } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { StatusBadge, type StatusKind } from "../../ui/badges";
import { Block, ErrorState } from "../../ui/core";
import { JOURNEY_ID, openJourney, resultOf, resultTone, stageAnchor } from "./calls";

type Journey = Schemas["JourneyOut"];
type Stage = Schemas["StageOut"];
type Call = Schemas["CallOut"];
type Step = Schemas["WaterfallOut"];
type Contact = Schemas["ContactOut"];

const LOOK: Record<Stage["state"], { kind: StatusKind; label: string }> = {
  done: { kind: "pass", label: "Done" },
  current: { kind: "working", label: "Next up" },
  waiting: { kind: "check", label: "Waiting for you" },
  held: { kind: "check", label: "Held" },
  failed: { kind: "fail", label: "Failed" },
  stopped: { kind: "unknown", label: "Stopped" },
  pending: { kind: "unknown", label: "Not reached" },
};
const MARK: Record<Stage["state"], string> = {
  done: "border-good-dot bg-good-soft text-good",
  current: "border-working-dot bg-working-soft text-working",
  waiting: "border-attention-dot bg-attention-soft text-attention",
  held: "border-attention-dot bg-attention-soft text-attention",
  failed: "border-error-dot bg-error-soft text-error",
  stopped: "border-line-strong bg-surface-2 text-ink-2",
  pending: "border-line bg-surface text-faint",
};

/** The calls that look for an email address and prove it: the finders, the verifiers and the catch-all check. */
const EMAIL_OPS = new Set(["find", "verify", "submit"]);
const OP_WORD: Record<string, string> = { find: "Look for the address", verify: "Check the address", submit: "Catch-all check" };

/** The stage worth opening first: the one blocked or next, else the last one done. */
function firstStage(stages: Stage[]): string | undefined {
  const open = stages.find((s) => s.state !== "done" && s.state !== "pending");
  return (open ?? [...stages].reverse().find((s) => s.state === "done") ?? stages[0])?.key;
}

/**
 * The record's journey, stage by stage: when each was reached, what happened, the credits its calls
 * used, what comes next, and how the record was added. The email stage lists the address lookups
 * in the order they were tried. Read from `GET /api/companies/{id}/journey` and `/waterfall`.
 */
export function JourneyCard({ companyId, contacts }: { companyId: string; contacts: Contact[] }) {
  const { words } = useMode();
  const path = { params: { path: { company_id: companyId } } };
  const journey = useQuery({ queryKey: ["journey", companyId], queryFn: () => ok(client.GET("/api/companies/{company_id}/journey", path)) });
  const waterfall = useQuery({ queryKey: ["waterfall", companyId], queryFn: () => ok(client.GET("/api/companies/{company_id}/waterfall", path)) });
  const record = words.record.toLowerCase();

  return (
    <section id={JOURNEY_ID} aria-labelledby="journey-title" className="card scroll-mt-24 p-5">
      <h2 id="journey-title" tabIndex={-1} className="mb-4 text-title font-semibold text-ink outline-none">
        Journey
      </h2>
      {journey.isPending ? (
        <div className="space-y-2">
          <Block className="h-16" />
          <Block className="h-40" />
        </div>
      ) : journey.isError ? (
        <ErrorState title={`We couldn't load this ${record}'s journey`} onRetry={() => void journey.refetch()} />
      ) : (
        <JourneyBody journey={journey.data} waterfall={waterfall} contacts={contacts} />
      )}
    </section>
  );
}

function JourneyBody({ journey, waterfall, contacts }: { journey: Journey; waterfall: { data?: Step[]; isPending: boolean; isError: boolean; refetch: () => unknown }; contacts: Contact[] }) {
  const { words } = useMode();
  const kind = useKind();
  const search = useSearch({ strict: false }) as { tab?: string };
  const record = words.record.toLowerCase();
  const [open, setOpen] = useState<Set<string>>(() => new Set([firstStage(journey.stages)].filter((k): k is string => !!k)));
  const blocked = journey.stages.some((s) => ["held", "failed", "stopped", "waiting"].includes(s.state));
  const done = journey.stages.filter((s) => s.state === "done").length;
  const callCredits = journey.total_credits_milli - (journey.lead_charges_milli ?? 0);

  // Opened from an old link (`/leads/{id}/journey`, `?tab=journey`) or a `#journey...` address: go there once.
  const went = useRef(false);
  useEffect(() => {
    if (went.current) return;
    const hash = window.location.hash.slice(1);
    const key = hash.startsWith("journey-stage-") ? hash.slice("journey-stage-".length) : undefined;
    if (hash === JOURNEY_ID || key || search.tab === "journey") {
      went.current = true;
      requestAnimationFrame(() => openJourney(key));
    }
  }, [search.tab]);

  const toggle = (key: string, isOpen: boolean) =>
    setOpen((now) => {
      if (now.has(key) === isOpen) return now;
      const next = new Set(now);
      if (isOpen) next.add(key);
      else next.delete(key);
      return next;
    });

  return (
    <>
      <div className={`mb-4 rounded-lg border px-4 py-3 ${blocked ? "border-attention-dot/40 bg-attention-soft" : "border-line bg-surface-2"}`}>
        <p className="text-body font-semibold text-ink">{journey.headline || "Not known"}</p>
        <p className="mt-1 text-body text-ink-2">
          <span className="font-semibold text-ink">What happens next: </span>
          {journey.next_step || "Not known"}
        </p>
      </div>

      <dl className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Tile label="Stages done" value={`${done} of ${journey.stages.length}`} />
        <Tile label={`Credits used on this ${record}`} value={credits(journey.total_credits_milli)} />
        <Tile label={`Per-${record} charges`} value={credits(journey.lead_charges_milli ?? 0)} />
        <Tile label="Credits on calls" value={credits(callCredits)} />
      </dl>

      <ol className="space-y-2" aria-label={`Stages of this ${record}`}>
        {journey.stages.map((stage, i) => (
          <li key={stage.key}>
            <StageFold
              stage={stage}
              number={i + 1}
              open={open.has(stage.key)}
              onToggle={(isOpen) => toggle(stage.key, isOpen)}
              extra={stage.key === "email" ? <Waterfall stage={stage} state={waterfall} contacts={contacts} /> : null}
              calls={stage.key === "email" ? stage.calls.filter((c) => !EMAIL_OPS.has(c.operation)) : stage.calls}
              kind={kind}
            />
          </li>
        ))}
      </ol>

      <div className="mt-5 rounded-lg border border-line bg-surface-2 px-4 py-3">
        <h3 className="text-body font-semibold text-ink">How this {record} was added</h3>
        <p className="mt-1 text-body text-ink">{journey.origin.how || "Not known"}</p>
        <p className="mt-0.5 text-small text-muted">
          {journey.origin.at ? moment(journey.origin.at) : "Date not known"}
          {" · "}
          {journey.origin.by ? `by ${journey.origin.by}` : "who added it: not known"}
        </p>
        {journey.origin.facts.length > 0 && <Facts facts={journey.origin.facts} />}
      </div>
    </>
  );
}

function Tile({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0 rounded-lg border border-line bg-surface-2 px-3 py-2.5">
      <dt className="text-small text-muted">{label}</dt>
      <dd className="tnum mt-0.5 text-heading font-semibold text-ink">{value}</dd>
    </div>
  );
}

function StageFold({ stage, number, open, onToggle, extra, calls, kind }: { stage: Stage; number: number; open: boolean; onToggle: (open: boolean) => void; extra: ReactNode; calls: Call[]; kind: ReturnType<typeof useKind> }) {
  // [hydrogen] Fall back to pending styling if the server sends an unknown stage state.
  const look = LOOK[stage.state] ?? LOOK.pending;
  const mark = MARK[stage.state] ?? MARK.pending;
  const name = journeyStage(stage, kind);
  const when = stage.reached_at ? moment(stage.reached_at) : stage.state === "done" ? "Date not known" : null;
  return (
    <details id={stageAnchor(stage.key)} open={open} onToggle={(e) => onToggle((e.currentTarget as HTMLDetailsElement).open)} className="scroll-mt-24 rounded-lg border border-line bg-surface">
      <summary className="flex min-h-14 cursor-pointer list-none items-center gap-3 rounded-lg px-3 py-2.5 outline-none focus-visible:ring-2 focus-visible:ring-primary/40 sm:px-4 [&::-webkit-details-marker]:hidden">
        <span aria-hidden className={`tnum flex size-8 shrink-0 items-center justify-center rounded-full border text-small font-semibold ${mark}`}>
          {String(number).padStart(2, "0")}
        </span>
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className={`text-body font-semibold ${stage.state === "pending" ? "text-ink-2" : "text-ink"}`}>{name}</span>
            <StatusBadge kind={look.kind} label={look.label} />
          </span>
          {when && <span className="mt-0.5 block text-small text-muted">{stage.reached_at ? `Reached ${when}` : when}</span>}
        </span>
        <span className="tnum shrink-0 text-right text-small text-ink-2">{stage.calls.length > 0 ? credits(stage.credits_milli) : stage.state === "pending" ? "" : "No calls"}</span>
        <ChevronDown className={`size-5 shrink-0 text-muted transition-transform duration-150 ${open ? "rotate-180" : ""}`} aria-hidden />
      </summary>
      <div className="space-y-4 border-t border-line px-3 py-3 sm:px-4">
        <p className="text-body text-ink">{stage.summary || (stage.state === "pending" ? "Not reached yet." : "Nothing recorded for this stage.")}</p>

        {stage.incidents.length > 0 && (
          <div>
            <h4 className="mb-2 text-small font-semibold text-ink-2">Holds, failures and overrides</h4>
            <ul className="space-y-2">
              {stage.incidents.map((incident, i) => (
                <li key={i} className="flex items-start gap-2 rounded-lg border border-attention-dot/40 bg-attention-soft px-3 py-2">
                  <AlertTriangle className="mt-0.5 size-4 shrink-0 text-attention" aria-hidden />
                  <div className="min-w-0 text-body break-words text-ink">
                    {incident.text}
                    <div className="text-label text-muted">{moment(incident.at)}</div>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        )}

        {stage.facts.length > 0 && (
          <div>
            <h4 className="mb-2 text-small font-semibold text-ink-2">What happened</h4>
            <Facts facts={stage.facts} />
          </div>
        )}

        {extra}

        {calls.length > 0 && <CallList calls={calls} title={stage.key === "email" ? "Other calls" : kind === "job_seeker" ? "Service and model calls" : "Vendor and model calls"} />}
      </div>
    </details>
  );
}

function Facts({ facts }: { facts: Schemas["FactOut"][] }) {
  return (
    <dl className="mt-2 grid gap-x-4 gap-y-1.5 text-body sm:grid-cols-[minmax(0,12rem)_minmax(0,1fr)]">
      {facts.map((f, i) => (
        <div key={i} className="contents">
          <dt className="text-small text-muted sm:text-body">{f.label}</dt>
          <dd className="mb-1 min-w-0 break-words text-ink sm:mb-0">{f.value || "Not known"}</dd>
        </div>
      ))}
    </dl>
  );
}

function CallList({ calls, title }: { calls: Call[]; title: string }) {
  return (
    <div>
      <h4 className="mb-2 text-small font-semibold text-ink-2">{title}</h4>
      <ul className="divide-y divide-line rounded-lg border border-line">
        {calls.map((c, i) => {
          const result = resultOf(c);
          return (
            <li key={i} className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 px-3 py-2">
              <span className="min-w-0 flex-1">
                <span className="font-semibold text-ink">{serviceName(c.provider)}</span>
                <span className="text-ink-2"> · {c.asked?.trim() || OP_WORD[c.operation] || c.operation.replaceAll("_", " ")}</span>
                <span className="block text-label text-muted">{moment(c.at)}</span>
              </span>
              <span className={`text-small ${resultTone(c, result)}`}>{result}</span>
              <span className="tnum w-20 shrink-0 text-right text-small text-ink-2">
                {credits(c.credits_milli)}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/**
 * The email waterfall: every lookup and check for an address, in the order tried, with what each
 * got and cost. The call that found the address in use is the first lookup that got a result from
 * the service the address records as its finder, for that person.
 */
function Waterfall({ stage, state, contacts }: { stage: Stage; state: { data?: Step[]; isPending: boolean; isError: boolean; refetch: () => unknown }; contacts: Contact[] }) {
  const kind = useKind();
  const seeker = kind === "job_seeker";
  if (state.isPending) return <Block className="h-24" />;
  if (state.isError) return <ErrorState title="We couldn't load the address lookups" onRetry={() => void state.refetch()} />;
  const steps = (state.data ?? []).filter((s) => EMAIL_OPS.has(s.operation));
  if (steps.length === 0) return stage.state === "pending" ? null : <p className="text-small text-muted">No address lookups yet.</p>;

  const person = (id: string | null) => (id ? contacts.find((c) => c.id === id) : undefined);
  // For each person, the service that found their address, as the address itself records it.
  const finders = new Map<string, string>();
  for (const c of contacts) {
    // [hydrogen] Prefer the primary address's finder (don't fall back to a secondary address when primary has none).
    const primary = c.emails.find((e) => e.is_primary);
    const found = primary ?? c.emails.find((e) => e.found_by);
    const finder = found?.found_by?.trim();
    if (finder) finders.set(c.id, finder);
  }
  const winners = new Set<number>();
  for (const [contactId, finder] of finders) {
    const i = steps.findIndex((s) => s.contact_id === contactId && s.operation === "find" && s.provider === finder && (s.outcome === "hit" || s.outcome === "cache_hit"));
    if (i >= 0) winners.add(i);
  }
  // A finder the address names that no listed lookup matches (an address from the site, say): say so, in its own words.
  const unmatched = [...finders].filter(([contactId, finder]) => !steps.some((s, i) => winners.has(i) && s.contact_id === contactId && s.provider === finder));
  const total = steps.reduce((n, s) => n + s.credits_milli, 0);

  return (
    <div>
      <h4 className="mb-2 text-small font-semibold text-ink-2">{seeker ? "How the address was found" : "How the email was found"}, in order</h4>
      <ol className="divide-y divide-line rounded-lg border border-line">
        {steps.map((s, i) => {
          const who = person(s.contact_id);
          const result = resultOf(s);
          return (
            <li key={i} className={`flex gap-3 px-3 py-2.5 ${winners.has(i) ? "bg-good-soft" : ""}`}>
              <span aria-hidden className="tnum w-6 shrink-0 pt-0.5 text-small text-muted">
                {i + 1}.
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <span className="font-semibold text-ink">{serviceName(s.provider)}</span>
                  <span className="text-ink-2">{OP_WORD[s.operation]}</span>
                  {winners.has(i) && <StatusBadge kind="verified" label="Found the address" />}
                </div>
                <div className="mt-0.5 text-small break-words text-ink-2">
                  {s.asked?.trim() || "What it asked: not recorded"}
                  {/* [hydrogen] Treat whitespace-only full_name the same as missing */}
                  {who && <span className="text-muted"> · for {who.full_name?.trim() || "a person with no name"}</span>}
                </div>
                <div className="text-label text-muted">{moment(s.at)}</div>
              </div>
              <div className="shrink-0 text-right">
                <div className={`text-small ${resultTone(s, result)}`}>{result}</div>
                <div className="tnum text-small text-ink-2">{credits(s.credits_milli)}</div>
              </div>
            </li>
          );
        })}
      </ol>
      <p className="mt-2 text-small text-muted">
        {steps.length} {steps.length === 1 ? "try" : "tries"}, {credits(total)} in all.
        {/* [hydrogen] Treat whitespace-only full_name the same as missing */}
        {unmatched.map(([contactId, finder]) => ` ${person(contactId)?.full_name?.trim() || "One person"}'s address: found by ${serviceName(finder)}.`).join("")}
      </p>
    </div>
  );
}
