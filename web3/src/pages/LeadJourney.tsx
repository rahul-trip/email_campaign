import { useQuery } from "@tanstack/react-query";

import { AlertCircle, Check, Clock, Coins, FileText, Info, Layers, Users, X } from "lucide-react";
import { useState, type KeyboardEvent } from "react";
import { client, ok, type Schemas } from "../api/client";
import { JOURNEY_POLICY_STAGE, PolicySkip } from "../components/PolicySkip";
import { SkipCheck } from "../components/SkipCheck";
import { StatusBadge } from "../components/StatusBadge";
import { Callout, Card, Facts, Label, Problem, Skeleton, Table, Td, Th } from "../ui/compat";
import { cx } from "../lib/cx";
import { credits, words } from "../lib/format";
import { callOutcome, describe, emailStatus, journeyStage } from "../lib/status";
import { useNoCountryRules } from "../lib/setup";
import { sayFor, useKind, useSay, useWhen } from "../lib/words";

type Stage = Schemas["StageOut"];
type State = Stage["state"];

const LOOK: Record<State, { dot: string; label: string; icon: typeof Check }> = {
  done: { dot: "bg-good text-on-fill", label: "Done", icon: Check },
  current: { dot: "bg-working text-on-fill", label: "Next up", icon: Clock },
  waiting: { dot: "bg-attention text-on-fill", label: "Your turn", icon: Clock },
  held: { dot: "bg-attention text-on-fill", label: "Held", icon: AlertCircle },
  failed: { dot: "bg-error text-on-fill", label: "Failed", icon: X },
  stopped: { dot: "bg-error text-on-fill", label: "Stopped", icon: X },
  pending: { dot: "bg-surface-3 text-muted", label: "Not reached", icon: Clock },
};

/** The stage worth looking at first: the one blocked or waiting, else the last one done. */
function firstStage(stages: Stage[]): string {
  const open = stages.find((s) => s.state !== "done" && s.state !== "pending");
  return (open ?? [...stages].reverse().find((s) => s.state === "done") ?? stages[0]).key;
}

/** The journey of one lead, shown as a tab on its page. */
export function JourneyView({ companyId }: { companyId: string }) {
  const when = useWhen();
  const say = useSay();
  const path = { params: { path: { company_id: companyId } } };
  const journey = useQuery({ queryKey: ["journey", companyId], queryFn: () => ok(client.GET("/api/companies/{company_id}/journey", path)) });
  const lead = useQuery({ queryKey: ["lead", companyId], queryFn: () => ok(client.GET("/api/companies/{company_id}", path)) });
  const [picked, setPicked] = useState<string | null>(null);

  if (journey.isPending || lead.isPending) return <Skeleton rows={8} />;
  if (journey.isError || lead.isError) return <Problem error={journey.error ?? lead.error} />;

  const { contacts, messages } = lead.data;
  const trail = journey.data;
  const selected = trail.stages.find((s) => s.key === (picked ?? firstStage(trail.stages))) ?? trail.stages[0];
  const finished = trail.stages.filter((s) => s.state === "done").length;
  const blocked = trail.stages.some((s) => ["held", "failed", "stopped", "waiting"].includes(s.state));

  return (
    <>
      <div data-tour="journey-header" className="mb-5">
        <Callout tone={blocked ? "attention" : "info"} title={trail.headline} className="text-body">
          <span className="font-semibold">What happens next: </span>
          {trail.next_step}
        </Callout>
      </div>

      <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Tile icon={<Layers className="size-4" />} label="Stages done" value={`${finished} of ${trail.stages.length}`} />
        <Tile icon={<Coins className="size-4" />} label={say("AI credits used on this lead", "AI credits used on this company")} value={credits(trail.total_credits_milli)} />
        <Tile icon={<Users className="size-4" />} label="People found" value={String(contacts.length)} />
        <Tile icon={<FileText className="size-4" />} label={say("Emails written", "Notes written")} value={String(messages.length)} />
      </div>

      <Stepper stages={trail.stages} selected={selected.key} onPick={setPicked} />

      <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <StagePanel stage={selected} lead={lead.data} />
        <Card tour="journey-origin" title={say("How this lead arrived", "How this company arrived")}>
          <p className="text-body font-medium">{trail.origin.how}</p>
          <p className="mt-0.5 text-small text-muted">
            {when(trail.origin.at)}
            {trail.origin.by && ` · by ${trail.origin.by}`}
          </p>
          {trail.origin.facts.length > 0 && (
            <div className="mt-3">
              <Facts facts={trail.origin.facts} />
            </div>
          )}
        </Card>
      </div>
    </>
  );
}

function Tile({ icon, label, value }: { icon: React.ReactNode; label: string; value: string }) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-line bg-surface p-3.5">
      <span className="flex size-8 items-center justify-center rounded-lg bg-surface-3 text-muted" aria-hidden>
        {icon}
      </span>
      <div>
        <div className="tnum text-title font-semibold text-ink">{value}</div>
        <div className="text-label text-muted">{label}</div>
      </div>
    </div>
  );
}

function Stepper({ stages, selected, onPick }: { stages: Stage[]; selected: string; onPick: (key: string) => void }) {
  const kind = useKind();
  const say = useSay();
  const move = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const next = stages[(index + step + stages.length) % stages.length];
    onPick(next.key);
    document.getElementById(`stage-${next.key}`)?.focus();
  };
  return (
    <Card tour="journey-stages" className="overflow-x-auto">
      <ol role="tablist" aria-label={say("Stages of this lead", "Stages of this company")} className="flex min-w-[720px] items-start">
        {stages.map((stage, index) => {
          const look = LOOK[stage.state];
          const Icon = look.icon;
          const active = stage.key === selected;
          return (
            <li key={stage.key} role="presentation" className="relative flex flex-1 flex-col items-center">
              {index > 0 && <span aria-hidden className={cx("absolute right-1/2 top-[18px] h-0.5 w-full", stage.state === "pending" ? "bg-line" : "bg-good")} />}
              <button
                id={`stage-${stage.key}`}
                type="button"
                role="tab"
                aria-selected={active}
                aria-controls="stage-panel"
                tabIndex={active ? 0 : -1}
                onClick={() => onPick(stage.key)}
                onKeyDown={(e) => move(e, index)}
                className={cx("relative z-10 flex flex-col items-center gap-1.5 rounded-lg px-2 py-1 outline-none focus-visible:ring-2 focus-visible:ring-primary/40", active && "bg-surface-2")}
              >
                <span className={cx("flex size-8 items-center justify-center rounded-full ring-4 ring-surface", look.dot, active && "outline outline-2 outline-offset-2 outline-primary-container")}>
                  <Icon className="size-4" aria-hidden />
                </span>
                <span className={cx("text-center text-small", active ? "font-semibold" : "text-muted")}>{journeyStage(stage, kind)}</span>
                <span className="text-label text-muted">{look.label}</span>
              </button>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

function StagePanel({ stage, lead }: { stage: Stage; lead: Schemas["LeadOut"] }) {
  const kind = useKind();
  const when = useWhen();
  const noRules = useNoCountryRules();
  const policyStage = JOURNEY_POLICY_STAGE[stage.key];
  const company = lead.company;
  // Offer the skip where the country rule stopped this lead, or where it is already skipped.
  const stoppedHere =
    (lead.held_at && lead.held_at === policyStage) ||
    (stage.key === "qualification" && company.status === "disqualified" && (company.policy_decision as { outcome?: string } | null)?.outcome === "block");
  const skippedFromHere = company.policy_skip_from === policyStage;
  // The email step stopped on addresses it could not prove: offer to skip the check on them.
  const stuckOnEmail =
    stage.key === "email" &&
    ((company.status === "failed" && company.failed_stage === "email") || (company.status === "held" && (company.hold_reason ?? "").startsWith("catch_all")));
  const addresses = lead.contacts.filter((c) => c.status === "candidate" || c.status === "active").flatMap((c) => c.emails.filter((e) => e.email).map((e) => ({ person: c.full_name, email: e })));
  const look = LOOK[stage.state];
  return (
    <div id="stage-panel" role="tabpanel" aria-labelledby={`stage-${stage.key}`} data-tour="journey-stage">
      <Card
        title={
          <span className="flex items-center gap-2">
            {journeyStage(stage, kind)}
            <span className={cx("rounded-full px-2 py-0.5 text-label font-medium", stage.state === "done" ? "bg-good-soft text-good" : stage.state === "pending" ? "bg-surface-3 text-muted" : ["failed", "stopped"].includes(stage.state) ? "bg-error-soft text-error" : "bg-attention-soft text-attention")}>
              {look.label}
            </span>
          </span>
        }
        actions={<span className="font-mono text-small text-muted">{credits(stage.credits_milli)}</span>}
      >
        <p className="text-body leading-relaxed">{stage.summary || "Nothing recorded for this stage yet."}</p>
        {stage.reached_at && <p className="mt-1 text-label text-muted">Reached {when(stage.reached_at)}</p>}

        {stage.incidents.length > 0 && (
          <div className="mt-4 space-y-2">
            <Label>Holds, failures and overrides</Label>
            {stage.incidents.map((incident, i) => (
              <Callout key={i} tone="attention">
                {incident.text}
                <div className="mt-0.5 text-label opacity-80">{when(incident.at)}</div>
              </Callout>
            ))}
          </div>
        )}

        {stuckOnEmail && addresses.length > 0 && (
          <div className="mt-4" data-tour="journey-skip-check">
            <Label className="mb-2">Addresses the check could not prove</Label>
            <ul className="space-y-1.5">
              {addresses.map(({ person, email }) => (
                <li key={email.id} className="flex flex-wrap items-center gap-2 text-small">
                  <span className="font-mono">{email.email}</span>
                  <span className="text-muted">
                    {person ?? "unknown"} · {kind === "job_seeker" ? describe(emailStatus, email.status, kind).label : words(email.status)}
                  </span>
                  <SkipCheck email={email} personName={person} />
                </li>
              ))}
            </ul>
          </div>
        )}

        {policyStage && !noRules && (stoppedHere || skippedFromHere) && (
          <div className="mt-4" data-tour="journey-policy-skip">
            <Label className="mb-2">Country rule</Label>
            <PolicySkip company={company} heldAt={lead.held_at} preset={policyStage} />
          </div>
        )}

        {stage.facts.length > 0 && (
          <div className="mt-4">
            <Label className="mb-2 flex items-center gap-1.5">
              <Info className="size-3.5" aria-hidden /> Details
            </Label>
            <Facts facts={stage.facts} />
          </div>
        )}

        {stage.calls.length > 0 && (
          <div className="mt-4">
            <Label className="mb-2 flex items-center gap-1.5">
              <Coins className="size-3.5" aria-hidden /> {sayFor(kind)("Vendor calls", "Service calls")} · {credits(stage.credits_milli)}
            </Label>
            <Table className="rounded-lg border border-line">
              <thead>
                <tr>
                  <Th>When</Th>
                  <Th>{sayFor(kind)("Vendor", "Service")}</Th>
                  <Th>Call</Th>
                  <Th>Result</Th>
                  <Th className="text-right">AI credits</Th>
                </tr>
              </thead>
              <tbody>
                {stage.calls.map((call, i) => (
                  <tr key={i}>
                    <Td className="whitespace-nowrap text-small text-muted">{when(call.at)}</Td>
                    <Td className="font-medium">{call.provider}</Td>
                    <Td className="text-small">{words(call.operation)}</Td>
                    <Td>
                      <StatusBadge status={describe(callOutcome, call.outcome)} />
                    </Td>
                    <Td className="tnum text-right text-small">{credits(call.credits_milli)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </div>
        )}
        {stage.state === "pending" && stage.facts.length === 0 && <p className="mt-3 text-small text-muted">This stage has not started.</p>}
      </Card>
    </div>
  );
}
