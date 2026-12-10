import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Plus } from "lucide-react";
import type { ReactNode } from "react";
import { client, ok } from "../../api/client";
import { isViewing, useCurrent } from "../../app/session";
import { cx } from "../../lib/cx";
import { useMailboxState } from "../../lib/mailboxState";
import { useCounts } from "../../lib/usage";
import { setupDone, useSetup } from "../../lib/setup";
import { useMode } from "../../mode/ModeContext";
import { Block, buttonClass, Card, ErrorState } from "../../ui/core";
import { isLive, useRuns } from "../finding/runs-ui";
import { PAGE } from "../linkedin/data";
import { activeOf, readBrief, useCampaigns, useProfile, type Profile } from "../onboarding/api";
import { salaryFrom } from "../onboarding/job/form";
import { completeness, facts, firstName, greeting, haveKinds, mostValuableMissing, nextStep, rolesOfSearch, SOURCE_KINDS, sourcesNote, type Target } from "./nextStep";
import { poll } from "../../lib/poll";

const KIND_LABEL: Record<(typeof SOURCE_KINDS)[number], string> = { resume: "Résumé", linkedin: "LinkedIn", github: "GitHub", website: "Website" };
const tap = "inline-flex min-h-8 items-center pointer-coarse:min-h-11";
const go = (t: Target) => ({ to: t.to, search: t.search as never });

/**
 * The welcome above Today: a greeting, the one next step, and a snapshot of the profile.
 * Each card reads and fails on its own; the page below never waits for it.
 */
export function Welcome({ children }: { children?: ReactNode }) {
  const { mode, words } = useMode();
  const { me, workspace } = useCurrent();
  const job = mode === "job";
  const profile = useProfile();
  const name = firstName(me.user.name, (profile.data as Profile | undefined)?.signature_name);
  return (
    <section aria-label="Welcome" data-tour="welcome" className="mb-6 grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
      <div className="min-w-0 space-y-4 lg:col-span-8">
        <div>
          <p className="text-label font-semibold uppercase tracking-wide text-muted">{new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" })}</p>
          <h2 className="mt-1 text-page font-semibold text-ink">{`${greeting(new Date().getHours())}${name ? `, ${name}` : ""}`}</h2>
          <Summary />
        </div>
        <NextStepCard job={job} nouns={{ message: words.message.toLowerCase(), messages: words.messages.toLowerCase() }} profile={profile} kind={workspace.kind} />
        {children}
      </div>
      <div className="min-w-0 lg:col-span-4">
        <ProfileLine job={job} profile={profile} />
        <div className="max-lg:hidden">
          <Snapshot job={job} profile={profile} />
        </div>
      </div>
    </section>
  );
}

function Summary() {
  const { words } = useMode();
  const { review, needsYou, ready } = useCounts();
  if (!ready) return null;
  return (
    <p className="mt-1 text-body text-muted">
      {review} {review === 1 ? words.message.toLowerCase() : words.messages.toLowerCase()} to approve · {needsYou} {needsYou === 1 ? "needs" : "need"} you
    </p>
  );
}

const useSources = (enabled: boolean) => useQuery({ queryKey: ["candidate-sources"], queryFn: () => ok(client.GET("/api/candidate/sources")), staleTime: 10_000, enabled });

/** The profile's facts as the snapshot and the next step both read them. */
export function useFacts(job: boolean, profile: ReturnType<typeof useProfile>) {
  const campaigns = useCampaigns();
  const sources = useSources(job);
  const active = activeOf(campaigns.data);
  const salary = job ? salaryFrom(active?.icp_description) : null;
  const salaryText = salary ? [salary.currency, salary.salary].filter(Boolean).join(" ") : "";
  const segments = !job && active ? readBrief(active.icp_brief).segments : [];
  const fs = profile.data ? facts(job ? "job" : "customer", profile.data as Profile, { salary: salaryText, segments, roles: job ? rolesOfSearch(active?.icp_description, active?.target_titles) : [] }) : null;
  const have = job && sources.data ? haveKinds(sources.data.counted_kinds.concat(sources.data.sources.map((s) => s.kind))) : null;
  return { fs, have, sources, loading: !!profile.isPending || campaigns.isPending };
}

function NextStepCard({ job, nouns, profile, kind }: { job: boolean; nouns: { message: string; messages: string }; profile: ReturnType<typeof useProfile>; kind: string | null | undefined }) {
  const setup = useSetup();
  const readOnly = isViewing(useCurrent().workspace);
  const { status, review } = useCounts();
  const runs = useRuns();
  const { fs, have } = useFacts(job, profile);
  const mailbox = useMailboxState();
  const campaigns = useCampaigns();
  const drafts = useQuery({
    queryKey: ["linkedin", "today"],
    queryFn: () => ok(client.GET("/api/linkedin", { params: { query: { state: "drafted", sort: "fit", limit: PAGE } } })),
    ...poll.lists,
  });
  if (setup.isError || status.isError || drafts.isError)
    return <ErrorState title="We couldn't work out your next step" onRetry={() => { void setup.refetch(); void status.refetch(); void drafts.refetch(); }} />;
  if (!setup.data || !status.data || !drafts.data) return <Block className="h-36" aria-label="Loading your next step" />;
  const looked = Object.values(status.data.buckets ?? {}).reduce((a, b) => a + b, 0);
  const step = nextStep({
    setupDone: setupDone(kind, setup.data),
    review,
    linkedin: drafts.data.total,
    missing: fs ? mostValuableMissing(job ? "job" : "customer", fs, have) : null,
    searching: !!runs.data?.some(isLive),
    looked,
    nouns,
    seller: job ? undefined : { briefMissing: !!campaigns.data && !activeOf(campaigns.data)?.icp_brief, targets: looked, mailbox },
  });
  // A person who may only look is offered a look, not the work: nothing here changes anything for them.
  const primary = step.primary && readOnly && step.key === "review" ? { ...step.primary, label: step.primary.label.replace(/^Review/, "See") } : step.primary;
  return (
    <Card as="section" className="p-5 sm:p-6" aria-labelledby="next-step">
      <p className="text-label font-semibold uppercase tracking-wide text-muted">Your next step</p>
      <h3 id="next-step" className="mt-1 text-heading font-semibold text-ink">{step.title}</h3>
      <p className="mt-1 text-body text-ink-2">{step.detail}</p>
      <div className="mt-4 flex">
        {primary && <Link {...go(primary.target)} className={cx(buttonClass("primary"), "w-full sm:w-auto")}>{primary.label}</Link>}
        {step.secondary && <Link {...go(step.secondary.target)} className={cx(buttonClass("secondary"), "w-full sm:w-auto")}>{step.secondary.label}</Link>}
      </div>
    </Card>
  );
}

/** On a phone the profile is one line, so the notes come first: "5 of 6 details · Edit". */
function ProfileLine({ job, profile }: { job: boolean; profile: ReturnType<typeof useProfile> }) {
  const { fs } = useFacts(job, profile);
  const readOnly = isViewing(useCurrent().workspace);
  if (!fs) return null;
  const c = completeness(fs);
  return (
    <p data-testid="profile-line" className="flex items-center justify-between gap-3 rounded-card border border-line bg-surface px-4 py-2 text-small text-ink-2 lg:hidden">
      <span>{job ? "Your profile" : "Your company"}: {c.complete ? "complete" : `${c.filled} of ${c.total} details`}</span>
      {!readOnly && <Link {...go({ to: "/settings", search: { tab: "sender" } })} className={cx(tap, "font-semibold text-primary hover:underline")}>Edit</Link>}
    </p>
  );
}

function Snapshot({ job, profile }: { job: boolean; profile: ReturnType<typeof useProfile> }) {
  const { fs, have, loading } = useFacts(job, profile);
  const readOnly = isViewing(useCurrent().workspace);
  const edit: Target = { to: "/settings", search: { tab: "sender" } };
  return (
    <Card as="section" className="p-5" aria-labelledby="snapshot" data-testid="profile-snapshot">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h3 id="snapshot" className="text-heading font-semibold text-ink">{job ? "Your profile" : "Your company"}</h3>
        {!readOnly && <Link {...go(edit)} className={cx(tap, "text-small font-semibold text-primary hover:underline")}>Edit</Link>}
      </div>
      {profile.isError ? (
        <ErrorState title="We couldn't load your profile" onRetry={() => void profile.refetch()} />
      ) : loading || !fs ? (
        <Block className="h-48" aria-label="Loading your profile" />
      ) : (
        <SnapshotBody job={job} fs={fs} have={have} edit={edit} readOnly={readOnly} />
      )}
    </Card>
  );
}

function SnapshotBody({ job, fs, have, edit, readOnly }: { readOnly: boolean; job: boolean; fs: NonNullable<ReturnType<typeof useFacts>["fs"]>; have: ReturnType<typeof useFacts>["have"]; edit: Target }) {
  const c = completeness(fs);
  return (
    <>
      <dl className="space-y-2">
        {fs.map((f) => (
          <div key={f.key} className={cx("flex items-start justify-between gap-3 rounded-control px-2 py-1 text-small", f.missing && !f.optional && "bg-attention-soft")}>
            <dt className="shrink-0 text-muted">{f.label}</dt>
            <dd className="min-w-0 text-right text-ink">
              {f.missing ? (
                <span className="inline-flex items-center gap-2">{f.optional ? <span className="text-label text-muted">Optional</span> : <span className="text-label font-semibold text-attention">Needs check</span>}{!readOnly && <Link {...go(edit)} className={cx(tap, "font-semibold text-primary hover:underline")} aria-label={`Add ${f.label.toLowerCase()}${f.optional ? " (optional)" : ""}`}>Add</Link>}</span>
              ) : (
                <span className="break-words">{f.value}</span>
              )}
            </dd>
          </div>
        ))}
      </dl>
      {job && have && (
        <div className="mt-3">
          <ul className="flex flex-wrap gap-2" aria-label="Sources">
            {SOURCE_KINDS.map((k) =>
              have[k] ? (
                <li key={k} className="inline-flex min-h-8 items-center rounded-full bg-surface-3 px-3 text-small font-semibold text-ink-2 pointer-coarse:min-h-11">{KIND_LABEL[k]}</li>
              ) : (
                <li key={k}><Link {...go(edit)} className="inline-flex min-h-8 items-center gap-1 rounded-full border border-dashed border-line-strong px-3 text-small text-muted hover:text-ink pointer-coarse:min-h-11"><Plus className="size-3.5" aria-hidden />{KIND_LABEL[k]}</Link></li>
              ),
            )}
          </ul>
          <p className="mt-2 text-small text-muted">{sourcesNote(have)}</p>
        </div>
      )}
      <div className="mt-4 border-t border-line pt-3">
        <div className="h-2 overflow-hidden rounded-full bg-surface-3" role="progressbar" aria-valuemin={0} aria-valuemax={c.total} aria-valuenow={c.filled} aria-label="Profile completeness">
          <div className="h-full bg-primary" style={{ width: `${(c.filled / c.total) * 100}%` }} />
        </div>
        <p className="mt-2 text-small text-muted">{c.complete ? "Profile complete" : `${c.filled} of ${c.total} details filled`}</p>
      </div>
    </>
  );
}
