/**
 * A job seeker's setup: steps 2 to 5 (step 1 was making the workspace). The résumé is the one thing
 * asked for (2); everything else is suggested from it and added with a tap (3), then checked in
 * open fields and saved once, profile and job search together (4); the mailbox can wait (5). It
 * opens on the first step the server says is not done, so closing the page loses nothing that was
 * saved. The step is kept in the address (`?step=3`): Back and Forward move between steps, and a
 * reload stays put.
 */
import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { ArrowLeft, ArrowRight, Check, ChevronDown, CircleAlert } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { useCurrent } from "../../../app/session";
import { cx } from "../../../lib/cx";
import { SEEKER_STEPS, seekerProgress, type SeekerProgress } from "../../../lib/seeker";
import { useSetup } from "../../../lib/setup";
import { Button, buttonClass, Callout, Problem, Skeleton } from "../../../ui/core";
import { Ring } from "../../../ui/viz";
import { Mailboxes } from "../../Mailboxes";
import { Frame } from "../Frame";
import { CheckAndConfirm, useSavedSearch } from "./Confirm";
import { searchesQuery, senderQuery } from "./JobSearch";
import { useSeekerProfile, type SeekerProfileState } from "./Profile";
import { FoundAll, SourceCards, sourcesNeed, useSources, useSourcesBusy } from "./Sources";
import { Suggestions, useSuggest, wentToConfirm } from "./Suggest";

const ALL_DONE = SEEKER_STEPS.length + 1;
/** Why moving away waits while a save runs. */
const HOLD = "Wait a moment: your profile and job search are being saved.";
/** The header's height and a little air: a field scrolled or tabbed to stops below it, not under it. */
const UNDER_HEADER = "80px";
/** The page's name, and one line under it. */
const TITLES: Record<number, [string, string]> = {
  2: ["Your résumé", "Upload it, and we read the rest from it: who you are, your work and the jobs to look for. You add what is right with a tap. Nothing is saved until you confirm."],
  3: ["Here's what we suggest", "Read from your sources, each with where it comes from. Tap what is right to add it, or add everything at once. Nothing is filled in for you, and nothing is saved yet."],
  4: ["Check and confirm", "What you added, in open fields. Correct anything, tick that it is true and save: your notes to companies quote it, and your job search starts from it."],
  5: ["Connect your mailbox", "Each note you approve is saved as a draft in this mailbox. Nothing is sent until you press Send there yourself. You can skip this for now."],
};
/** Step 5 can wait; the others are needed before any note is written. */
const OPTIONAL = new Set([5]);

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

/** The step the address asks for, or null: 2 to 5, and "all set" only once every step is done. */
function askedStep(value: unknown, progress: SeekerProgress): number | null {
  if (value === "found") return 3; // an older address
  const n = Number(value);
  if (!Number.isInteger(n)) return null;
  if (n >= 2 && n <= SEEKER_STEPS.length) return n;
  return n === ALL_DONE && progress.next === ALL_DONE ? n : null;
}

function Steps({ progress }: { progress: SeekerProgress }) {
  const navigate = useNavigate();
  const { workspace } = useCurrent();
  // A save in flight (Check and confirm): moving to another step or leaving the page would drop it.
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
  // Past What we suggest in this browser (Next was pressed there): Check and confirm is where they were.
  const [first] = useState(() => (progress.next === 3 && wentToConfirm(workspace.id) ? 4 : progress.next));
  const asked = askedStep((useSearch({ strict: false }) as { step?: unknown }).step, progress);
  const step = asked ?? first;
  useEffect(() => {
    if (asked === null)
      void navigate({
        to: "/onboarding",
        search: { step: first } as never,
        replace: true,
      });
  }, [asked, first, navigate]);
  const profile = useSeekerProfile(); // kept here, so moving between steps does not lose what was typed
  const heading = useRef<HTMLHeadingElement>(null);
  const suggest = useSuggest(profile); // and what was added on What we suggest
  const saved = useSavedSearch();
  const go = (n: number, replace = false) => void navigate({ to: "/onboarding", search: { step: n } as never, replace });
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
  const done = [1, 2, 3, 4, 5].filter(progress.done).length;
  const finish = () => (progress.next === ALL_DONE ? open(ALL_DONE) : void navigate({ to: "/" }));
  const before = step - 1;
  const back = step > 2 && (
    <Button variant="secondary" disabled={busy} title={busy ? HOLD : undefined} onClick={() => open(before)}>
      <ArrowLeft className="size-4" aria-hidden /> Back
    </Button>
  );
  const [title, line] = TITLES[step] ?? ["You are all set", "Outbound works from here. You check every note."];
  const label = step > SEEKER_STEPS.length ? "All steps done" : `Step ${step} of ${SEEKER_STEPS.length}`;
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
            {step === 2 && <YourResume profile={profile} onSuggest={() => open(3)} onConfirm={() => open(4)} />}
            {step === 3 && (
              <Suggestions
                sg={suggest}
                profile={profile}
                back={back}
                onSources={() => open(2)}
                onNext={(fill) => {
                  if (fill) suggest.next(saved.part);
                  open(4);
                }}
              />
            )}
            {step === 4 && <CheckAndConfirm p={profile} sg={suggest} footer={back} onBusy={setBusy} onDone={() => go(5)} />}
            {step === 5 && <Mailbox back={back} done={progress.done(5)} onNext={finish} />}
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
        Steps 2 to 4 are needed before any note is written. You can move between steps; what you added stays.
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

/** The résumé, and behind one line the other sources. Uploading it is the one thing asked: reading starts by itself. */
function YourResume({ profile, onSuggest, onConfirm }: { profile: SeekerProfileState; /** What we suggest: where a draft goes first. */ onSuggest: () => void; onConfirm: () => void }) {
  const sources = useSources();
  const view = sources.data;
  const busy = useSourcesBusy(); // a draft started now would miss what is still being read
  const why = useId();
  // Pressed while it cannot go on: the reason beside it says so louder, instead of nothing happening.
  const [nudged, setNudged] = useState(false);
  const ready = Boolean(view?.ready) && !busy;
  // A draft from these same sources (made before, or kept from before a reload) is not made again unasked.
  const kept = profile.hasDraft && !profile.confirmedAt;
  const draft = () => {
    profile.draft.mutate();
    onSuggest();
  };
  // The résumé arrived while this step was open, and nothing is drafted or confirmed: read it now, unasked.
  const hadResume = useRef<boolean | null>(null);
  const hasResume = view ? view.sources.some((s) => s.kind === "resume" && s.counted) : null;
  useEffect(() => {
    if (hasResume === null || !profile.loaded) return;
    const arrived = hadResume.current === false && hasResume;
    hadResume.current = hasResume;
    if (arrived && ready && !kept && !profile.confirmedAt && !profile.draft.isPending) draft();
  }, [hasResume, ready, profile.loaded]); // eslint-disable-line react-hooks/exhaustive-deps
  if (sources.isError) return <Problem error={sources.error} />;
  if (!view) return <Skeleton shape="cards" rows={2} />;
  const others = view.sources.filter((s) => s.kind !== "resume").length;
  const press = () => {
    if (!ready) return setNudged(true);
    if (kept) onSuggest();
    else draft();
  };
  return (
    <>
      <SourceCards view={view} confirmed={Boolean(profile.confirmedAt)} part="resume" />
      <FoundAll view={view} />
      <details className="group card" data-testid="more-sources" open={others > 0 || (!hasResume && nudged) || undefined}>
        <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-2 gap-y-0.5 px-4 py-3 pointer-coarse:min-h-11">
          <ChevronDown className="size-4 -rotate-90 text-muted transition-transform group-open:rotate-0" aria-hidden />
          <span className="text-body font-semibold text-ink">Add more sources (optional)</span>
          <span className="text-small text-muted">{others > 0 ? `${others} added` : "GitHub, a website, your LinkedIn PDF or other documents make the suggestions better"}</span>
        </summary>
        <div className="border-t border-line p-4">
          <SourceCards view={view} confirmed={Boolean(profile.confirmedAt)} part="more" />
        </div>
      </details>
      <div className="flex flex-wrap items-center justify-end gap-3 border-t border-line pt-4">
        <p id={why} role="status" data-testid="sources-need" className={cx("min-w-0 flex-1 basis-64 text-body sm:text-right", nudged && !ready ? "text-attention" : "text-ink-2")}>
          <span aria-hidden className={cx("mr-2 inline-block size-2 rounded-full align-middle", view.ready ? "bg-good-dot" : "bg-attention-dot")} />
          {busy ? "Still reading…" : sourcesNeed(view)}
        </p>
        {(profile.confirmedAt || kept) && (
          <Button variant="secondary" aria-disabled={(kept && !ready) || undefined} aria-describedby={kept && !ready ? why : undefined} onClick={() => (!kept ? onConfirm() : !ready ? setNudged(true) : draft())}>
            {kept ? "Read again" : "Keep my profile"}
          </Button>
        )}
        <Button
          // Stays in the keyboard's path while it cannot be pressed; the reason is right beside it.
          variant={ready ? "primary" : "secondary"}
          aria-disabled={!ready || undefined}
          aria-describedby={!ready ? why : undefined}
          onClick={press}
        >
          {kept ? "Next: what we suggest" : "See what we suggest"} <ArrowRight className="size-4" aria-hidden />
        </Button>
      </div>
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
