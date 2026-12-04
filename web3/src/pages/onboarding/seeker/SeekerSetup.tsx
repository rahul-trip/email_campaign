/**
 * A job seeker's setup: steps 2 to 6 (step 1 was making the workspace). It opens on the first
 * step the server says is not done, so closing the page loses nothing that was saved. The step is
 * kept in the address (`?step=3`): Back and Forward move between steps, and a reload stays put.
 * Step 3 has two halves: What we found (`?step=found`: the facts and their sources, nothing saved)
 * and Your profile (the wording, checked and ticked). The server knows only the second.
 */
import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { ArrowLeft, ArrowRight, Check, ChevronDown, CircleAlert, ListChecks } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { useCurrent } from "../../../app/session";
import { cx } from "../../../lib/cx";
import { SEEKER_STEPS, seekerProgress, type SeekerProgress } from "../../../lib/seeker";
import { useSetup } from "../../../lib/setup";
import { Button, buttonClass, Callout, Problem, Skeleton } from "../../../ui/core";
import { Ring } from "../../../ui/viz";
import { Mailboxes } from "../../Mailboxes";
import { useFirstSearch } from "../FirstLeads";
import { Frame } from "../Frame";
import { FirstCompanies } from "./FirstCompanies";
import { useFound, WhatWeFound, type FoundState } from "./Found";
import { searchesQuery, senderQuery, useJobSearch, WantForm, wantKey } from "./JobSearch";
import { DraftNote, OwnAssistant, ProfileForm, useSeekerProfile, type SeekerProfileState } from "./Profile";
import { FoundAll, SourceCards, sourcesNeed, useSources, useSourcesBusy } from "./Sources";

const ALL_DONE = SEEKER_STEPS.length + 1;
/** What we found: the first half of step 3, so it sits between 2 and 3 and has no number of its own. */
const FOUND = 2.5;
const inAddress = (step: number) => (step === FOUND ? "found" : step);
/** Why moving away waits while a save runs. */
const HOLD = "Wait a moment: what you want is being saved.";
/** The header's height and a little air: a field scrolled or tabbed to stops below it, not under it. */
const UNDER_HEADER = "80px";
/** The page's name, and one line under it. */
const TITLES: Record<number, [string, string]> = {
  2: ["About you", "Give us at least two of these four. We read them and write a first draft of your profile; you check every line before anything is used."],
  [FOUND]: ["What we found", "Every fact below was read in your sources. Pick where they disagree and add what is missing. Nothing is saved yet: you check the wording on the next step."],
  3: ["Your profile", "Check two short parts: you, and your work. Your notes to companies quote them, so correct anything that is wrong."],
  4: ["What you want", "The jobs you want and the companies to look at. We use it to find companies and to choose who to write to."],
  5: ["Find your first companies", "We look for companies that fit what you want and research each one. Nothing is sent from here. You can skip this and search later."],
  6: ["Connect your mailbox", "Each note you approve is saved as a draft in this mailbox. Nothing is sent until you press Send there yourself. You can skip this for now."],
};
/** Steps 5 and 6 can wait; the others are needed before any note is written. */
const OPTIONAL = new Set([5, 6]);

export function SeekerSetup() {
  const { workspace } = useCurrent();
  const setup = useSetup();
  // Asked for beside the step list, not after it: the steps read them as soon as they open.
  const admin = workspace.role === "admin";
  useQuery({ ...senderQuery, enabled: admin });
  useQuery({ ...searchesQuery, enabled: admin });
  useSources(admin);
  if (workspace.role !== "admin")
    return (
      <Frame>
        <Callout className="mx-auto mt-20 max-w-lg">Setting up the workspace is for its admins. Ask one of them.</Callout>
      </Frame>
    );
  if (!setup.data)
    return (
      <Frame>
        <div className="mx-auto mt-12 max-w-2xl px-4">{setup.isError ? <Problem error={setup.error} /> : <Skeleton rows={6} />}</div>
      </Frame>
    );
  return <Steps progress={seekerProgress(setup.data.items)} />;
}

/** The step the address asks for, or null: 2 to 6, and "all set" only once every step is done. */
function askedStep(value: unknown, progress: SeekerProgress): number | null {
  if (value === "found") return FOUND;
  const n = Number(value);
  if (!Number.isInteger(n)) return null;
  if (n >= 2 && n <= SEEKER_STEPS.length) return n;
  return n === ALL_DONE && progress.next === ALL_DONE ? n : null;
}

function Steps({ progress }: { progress: SeekerProgress }) {
  const navigate = useNavigate();
  const { workspace } = useCurrent();
  // A save in flight (What you want): moving to another step or leaving the page would drop it.
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!busy) return;
    const stay = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", stay);
    return () => window.removeEventListener("beforeunload", stay);
  }, [busy]);
  useEffect(() => {
    const root = document.documentElement;
    const before = [root.style.scrollPaddingTop, root.style.scrollbarGutter];
    root.style.scrollPaddingTop = UNDER_HEADER;
    // A short step and a long one keep the same columns: the scroll bar's room is always kept.
    root.style.scrollbarGutter = "stable";
    return () => {
      [root.style.scrollPaddingTop, root.style.scrollbarGutter] = before as [string, string];
    };
  }, []);
  // With no step in the address, the first one not done, chosen once: a step that becomes done while it is open must not jump away.
  const [first] = useState(progress.next);
  const asked = askedStep((useSearch({ strict: false }) as { step?: unknown }).step, progress);
  const step = asked ?? first;
  useEffect(() => {
    if (asked === null)
      void navigate({
        to: "/onboarding",
        search: { step: inAddress(first) } as never,
        replace: true,
      });
  }, [asked, first, navigate]);
  const profile = useSeekerProfile(); // kept here, so moving between steps does not lose what was typed
  const heading = useRef<HTMLHeadingElement>(null);
  const found = useFound(profile); // and what was chosen on What we found
  const go = (n: number, replace = false) => void navigate({ to: "/onboarding", search: { step: inAddress(n) } as never, replace });
  // What the person presses waits for a save in flight; a save that finished moves on itself (`go`).
  const open = (n: number) => {
    if (!busy) go(n);
  };
  // Moving to another step (a button, Back or Forward) starts at its top, with the keyboard on its name.
  const shown = useRef(step);
  useEffect(() => {
    if (shown.current === step) return;
    shown.current = step;
    window.scrollTo({ top: 0 });
    heading.current?.focus({ preventScroll: true });
  }, [step]);
  const done = [1, 2, 3, 4, 5, 6].filter(progress.done).length;
  const finish = () => (progress.next === ALL_DONE ? open(ALL_DONE) : void navigate({ to: "/" }));
  // Back from Your profile is What we found while there is something found to go back to.
  const before = step === FOUND ? 2 : step === 3 ? (found.data ? FOUND : 2) : step - 1;
  const back = step > 2 && (
    <Button variant="secondary" disabled={busy} title={busy ? HOLD : undefined} onClick={() => open(before)}>
      <ArrowLeft className="size-4" aria-hidden /> Back
    </Button>
  );
  const [title, line] = TITLES[step] ?? ["You are all set", "Outbound works from here. You check every note."];
  const label = step > SEEKER_STEPS.length ? "All steps done" : `Step ${Math.ceil(step)} of ${SEEKER_STEPS.length}`;
  useEffect(() => {
    const before = document.title;
    document.title = step > SEEKER_STEPS.length ? `${title} · Outbound` : `${title} · ${label} · Outbound`;
    return () => {
      document.title = before;
    };
  }, [title, label, step]);
  return (
    <Frame
      solid
      hold={busy ? HOLD : undefined}
      finished={step === ALL_DONE}
      steps={
        <details key={step} className="relative mx-auto min-w-0 lg:hidden">
          <summary className="flex h-9 cursor-pointer list-none items-center gap-2 rounded-full border border-line bg-surface px-3 text-small font-semibold text-ink pointer-coarse:h-11">
            <Ring share={done / SEEKER_STEPS.length} size={20} stroke={3} tone="good" title={`${done} of ${SEEKER_STEPS.length} steps done`} />
            <span className="truncate">{label}</span>
            <ChevronDown className="size-4 text-muted" aria-hidden />
          </summary>
          <div className="absolute top-12 left-1/2 z-30 w-64 -translate-x-1/2 rounded-xl border border-line bg-surface p-2 shadow-3">
            <StepNav step={step} progress={progress} onOpen={open} busy={busy} />
          </div>
        </details>
      }
    >
      <div className="mx-auto grid max-w-[1080px] items-start gap-6 px-4 py-6 sm:px-6 lg:grid-cols-[200px_minmax(0,1fr)]">
        <div className="hidden lg:sticky lg:top-22 lg:block">
          <StepNav step={step} progress={progress} onOpen={open} busy={busy} tour />
        </div>
        <main className="min-w-0">
          <div key={step} className="animate-rise space-y-3">
            <header>
              <h1 ref={heading} tabIndex={-1} className="text-title font-semibold text-ink outline-none">
                {title}
              </h1>
              {line && <p className="max-w-[68ch] text-body text-ink-2">{line}</p>}
            </header>
            {step === 2 && <AboutYou profile={profile} onFound={() => open(FOUND)} onProfile={() => open(3)} />}
            {step === FOUND && <WhatWeFound f={found} profile={profile} back={back} onSources={() => open(2)} onProfile={(replace) => go(3, replace)} />}
            {step === 3 && <YourProfile profile={profile} found={found} onFound={() => open(FOUND)} done={progress.done(3)} missing={progress.missing(3)} back={back} onSources={() => open(2)} onNext={() => open(4)} />}
            {step === 4 && (
              <>
                {!progress.done(3) && <ProfileOpen missing={progress.missing(3)} onProfile={() => open(3)} />}
                <WhatYouWant profile={profile} back={back} keep={wantKey(workspace.id)} onBusy={setBusy} onNext={() => go(5)} />
              </>
            )}
            {step === 5 && <First back={back} done={progress.done(5)} confirmed={Boolean(profile.confirmedAt)} onProfile={() => open(3)} onWiden={() => open(4)} onNext={() => open(6)} />}
            {step === 6 && <Mailbox back={back} done={progress.done(6)} onNext={finish} />}
            {step === ALL_DONE && <AllSet />}
          </div>
        </main>
      </div>
    </Frame>
  );
}

/** The steps as a list to jump between: beside the page on a wide screen, behind the header's chip on a small one. */
function StepNav({ step, progress, onOpen, busy, tour }: { step: number; progress: SeekerProgress; onOpen: (step: number) => void; busy: boolean; tour?: boolean }) {
  return (
    <nav aria-label="Setup steps" data-tour={tour ? "onboarding-steps" : undefined}>
      <ol className="space-y-0.5">
        {SEEKER_STEPS.map((name, i) => {
          const row = "flex w-full items-center gap-2.5 rounded-lg px-2 py-1.5 text-left";
          const n = i + 1;
          const here = n === step;
          // A required step left open behind a ticked one says what it lacks, so the ticks do not mislead.
          const lacks = progress.skipped === n ? progress.missing(n) : null;
          const body = (
            <>
              <span
                className={cx(
                  "flex size-7 shrink-0 items-center justify-center rounded-full text-small font-semibold",
                  progress.done(n) ? "bg-good-soft text-good" : lacks ? "bg-attention-soft text-attention ring-1 ring-attention" : here ? "bg-primary text-primary-ink" : "border border-line-strong text-ink",
                )}
              >
                {progress.done(n) ? <Check className="size-4" aria-label="Done:" /> : lacks ? <CircleAlert className="size-4" aria-label="Needs you:" /> : n}
              </span>
              <span className="min-w-0">
                <span className={cx("block text-body", here ? "font-semibold text-ink" : "text-ink-2")}>{name}</span>
                {lacks ? (
                  <span className="block text-small text-attention">{lacks[0]!.toUpperCase() + lacks.slice(1)}</span>
                ) : (
                  OPTIONAL.has(n) && !progress.done(n) && <span className="block text-small text-muted">Optional</span>
                )}
              </span>
            </>
          );
          return (
            <li key={name}>
              {n === 3 && (
                <button
                  type="button"
                  aria-current={step === FOUND ? "step" : undefined}
                  aria-disabled={busy || undefined}
                  title={busy ? HOLD : undefined}
                  onClick={() => onOpen(FOUND)}
                  className={cx("press mb-0.5 transition-colors", row, step === FOUND ? "bg-primary-soft" : "hover:bg-surface-2", busy && step !== FOUND && "cursor-progress opacity-60")}
                >
                  <span className="flex size-7 shrink-0 items-center justify-center">
                    <span className={cx("flex size-5 items-center justify-center rounded-full", progress.done(3) ? "bg-good-soft text-good" : step === FOUND ? "bg-primary text-primary-ink" : "border border-line-strong text-ink-2")}>
                      {progress.done(3) ? <Check className="size-3" aria-label="Done:" /> : <ListChecks className="size-3" aria-hidden />}
                    </span>
                  </span>
                  <span className={cx("block text-body", step === FOUND ? "font-semibold text-ink" : "text-ink-2")}>What we found</span>
                </button>
              )}
              {n === 1 ? (
                <span className={row}>{body}</span>
              ) : (
                <button
                  type="button"
                  aria-current={here ? "step" : undefined}
                  aria-disabled={busy || undefined}
                  title={busy ? HOLD : undefined}
                  onClick={() => onOpen(n)}
                  className={cx("press transition-colors", row, here ? "bg-primary-soft" : "hover:bg-surface-2", busy && !here && "cursor-progress opacity-60")}
                >
                  {body}
                </button>
              )}
            </li>
          );
        })}
      </ol>
      <p className="mt-3 border-t border-line px-2 pt-3 text-small text-muted" data-testid="steps-legend">
        Steps 2 to 4 are needed before any note is written. You can move between steps; what you saved stays.
      </p>
    </nav>
  );
}

const Footer = ({ back, children }: { back: ReactNode; children?: ReactNode }) => (
  <div className="flex flex-wrap items-center justify-between gap-3">
    {back || <span />}
    {children}
  </div>
);

function AboutYou({ profile, onFound, onProfile }: { profile: SeekerProfileState; /** What we found: where a draft goes first. */ onFound: () => void; onProfile: () => void }) {
  const sources = useSources();
  const view = sources.data;
  const busy = useSourcesBusy(); // a draft started now would miss what is still being read
  const why = useId();
  // Pressed while it cannot draft: the reason beside it says so louder, instead of nothing happening.
  const [nudged, setNudged] = useState(false);
  if (sources.isError) return <Problem error={sources.error} />;
  if (!view) return <Skeleton shape="cards" rows={4} />;
  const blocked = !view.ready || busy;
  const draft = () => {
    profile.draft.mutate();
    onFound();
  };
  // A draft from these same sources (made before, or kept from before a reload) is not made again unasked.
  const kept = profile.hasDraft && !profile.confirmedAt;
  const press = () => {
    if (blocked) return setNudged(true);
    if (kept) onFound();
    else draft();
  };
  return (
    <>
      <SourceCards view={view} confirmed={Boolean(profile.confirmedAt)} />
      <FoundAll view={view} />
      <div className="flex flex-wrap items-center justify-end gap-3 border-t border-line pt-4">
        <p id={why} role="status" data-testid="sources-need" className={cx("min-w-0 flex-1 basis-64 text-body sm:text-right", nudged && blocked ? "text-attention" : "text-ink-2")}>
          <span aria-hidden className={cx("mr-2 inline-block size-2 rounded-full align-middle", view.ready ? "bg-good-dot" : "bg-attention-dot")} />
          <span className="font-semibold text-ink">{view.counted} of 4 added.</span> {busy ? "Still reading…" : sourcesNeed(view)}
        </p>
        {(profile.confirmedAt || kept) && (
          <Button variant="secondary" aria-disabled={(kept && blocked) || undefined} aria-describedby={kept && blocked ? why : undefined} onClick={() => (!kept ? onProfile() : blocked ? setNudged(true) : draft())}>
            {kept ? "Draft again" : "Keep my profile"}
          </Button>
        )}
        <Button
          // Stays in the keyboard's path while it cannot be pressed; the reason is right beside it.
          variant={blocked ? "secondary" : "primary"}
          aria-disabled={blocked || undefined}
          aria-describedby={blocked ? why : undefined}
          onClick={press}
        >
          {kept ? "Next: what we found" : "Draft my profile"}
        </Button>
      </div>
    </>
  );
}

/** On What you want while the profile is open: it can wait, but nothing is written until it is done. */
function ProfileOpen({ missing, onProfile }: { missing: string | null; onProfile: () => void }) {
  return (
    <Callout
      tone="attention"
      icon={<CircleAlert className="size-5 text-attention" aria-hidden />}
      title={`Your profile is not done${missing ? `: ${missing}` : ""}`}
      action={
        <Button variant="secondary" size="sm" className="pointer-coarse:h-11" onClick={onProfile}>
          Confirm your profile
        </Button>
      }
      className="max-sm:flex-col"
    >
      <p data-testid="profile-open">You can say what you want first, but no search starts and no note is written until you confirm it.</p>
    </Callout>
  );
}

function YourProfile({ profile, found, onFound, done, missing, back, onSources, onNext }: { profile: SeekerProfileState; found: FoundState; /** A draft started here is waited for, and read, on What we found. */ onFound: () => void; done: boolean; missing: string | null; back: ReactNode; onSources: () => void; onNext: () => void }) {
  const ready = useSources().data?.ready ?? true;
  if (!ready)
    return (
      <div className="card flex flex-wrap items-center gap-3 p-4">
        <p className="flex-1 text-body text-ink">We draft your profile from what you add on About you. Add at least two of the four first.</p>
        <Button onClick={onSources}>Go to About you</Button>
      </div>
    );
  return (
    <>
      <DraftNote p={profile} ready={ready} onDraft={onFound} />
      {!done && !profile.draft.isPending && (
        <p data-testid="profile-state" className="flex items-start gap-2 text-small text-ink-2">
          <CircleAlert className="mt-0.5 size-4 shrink-0 text-attention" aria-hidden />
          <span>
            <span className="font-semibold text-ink">Not done yet{missing && missing !== "not confirmed yet" ? `: ${missing}` : ""}.</span> Check both parts, tick “Everything here is true” and press Save my profile. No note is written before then.
          </span>
        </p>
      )}
      {!profile.draft.isPending && <OwnAssistant p={profile} />}
      {profile.draft.isPending ? <Skeleton rows={6} className="card p-4" /> : <ProfileForm p={profile} saveLabel="Save my profile" onSaved={onNext} footer={back} chip={found.chip} />}
    </>
  );
}

/** Roles, where and when are asked here, once, starting from the profile or its draft. */
function WhatYouWant({ profile, back, keep, onBusy, onNext }: { profile: SeekerProfileState; back: ReactNode; keep: string; onBusy: (busy: boolean) => void; onNext: () => void }) {
  const { roles_sought, geographic_focus, notice_period, overlap_hours } = profile.form;
  return <WantForm s={useJobSearch()} saveLabel="Save and continue" footer={back} onDone={onNext} prefs keep={keep} onBusy={onBusy} seed={{ roles_sought, geographic_focus, notice_period, overlap_hours }} />;
}

function First({ back, done, confirmed, onProfile, onWiden, onNext }: { back: ReactNode; done: boolean; confirmed: boolean; onProfile: () => void; onWiden: () => void; onNext: () => void }) {
  const f = useFirstSearch({ showLast: true });
  const on = f.added > 0 || done || Boolean(f.live);
  return (
    <>
      <FirstCompanies f={f} quiet={on} confirmed={confirmed} onProfile={onProfile} onWiden={onWiden} />
      <Footer back={back}>
        <Button variant={on ? "primary" : "ghost"} onClick={onNext}>
          {on ? "Next: your mailbox" : "Do this later"}
        </Button>
      </Footer>
    </>
  );
}

function Mailbox({ back, done, onNext }: { back: ReactNode; done: boolean; onNext: () => void }) {
  return (
    <>
      <Mailboxes />
      <Footer back={back}>
        <Button variant={done ? "primary" : "ghost"} onClick={onNext}>
          {done ? "Finish setup" : "Do this later"}
        </Button>
      </Footer>
    </>
  );
}

function AllSet() {
  return (
    <Link to="/" className={buttonClass("primary")}>
      Go to Today <ArrowRight className="size-4" aria-hidden />
    </Link>
  );
}
