/**
 * A job seeker's setup: steps 2 to 6 (step 1 was making the workspace). It opens on the first
 * step the server says is not done, so closing the page loses nothing that was saved.
 */
import { useIsMutating } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { ArrowLeft, ArrowRight, Check, ShieldCheck } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { useCurrent } from "../../../app/session";
import { cx } from "../../../lib/cx";
import { SEEKER_STEPS, seekerProgress, type SeekerProgress } from "../../../lib/seeker";
import { useSetup } from "../../../lib/setup";
import { Button, buttonClass, Callout, Problem, Skeleton } from "../../../ui/core";
import { Guide, type FullGuide } from "../../../ui/Guide";
import { Mailboxes } from "../../Mailboxes";
import { useFirstSearch } from "../FirstLeads";
import { Frame } from "../Frame";
import { FirstCompanies, searchLine } from "./FirstCompanies";
import { BriefView, useJobSearch, WantForm } from "./JobSearch";
import { DraftNote, ProfileForm, useSeekerProfile, whyNot, type SeekerProfileState } from "./Profile";
import { SourceCards, sourcesLine, useSources } from "./Sources";

type GuideText = Omit<FullGuide, "steps" | "step" | "compact">;

const ALL_DONE = SEEKER_STEPS.length + 1;
const TITLES: Record<number, [string, string]> = {
  2: ["Show us your work", "Add at least two of these four. We read them to draft your profile, and you check every word."],
  3: ["Check your profile", "Your notes quote this, so every line must be true."],
  4: ["Say what you want", "Which companies to look for, and who to write to there. You can change it later."],
  5: ["Find your first companies", "Let Outbound search, or add companies you already like."],
  6: ["Connect your mailbox", "Notes you approve are saved there as drafts, for you to send."],
};

export function SeekerSetup() {
  const { workspace } = useCurrent();
  const setup = useSetup();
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

function Steps({ progress }: { progress: SeekerProgress }) {
  const navigate = useNavigate();
  // Chosen once on opening: a step that becomes done while it is open must not jump away.
  const [step, setStep] = useState(progress.next);
  const profile = useSeekerProfile(); // kept here, so moving between steps does not lose what was typed
  const heading = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);
  const open = (n: number) => {
    moved.current = true;
    setStep(n);
  };
  useEffect(() => {
    if (!moved.current) return;
    window.scrollTo({ top: 0 });
    heading.current?.focus({ preventScroll: true });
  }, [step]);
  const done = [1, 2, 3, 4, 5, 6].filter(progress.done).length;
  const finish = () => (progress.next === ALL_DONE ? open(ALL_DONE) : void navigate({ to: "/" }));
  const back = step > 2 && (
    <Button variant="secondary" size="lg" className="max-sm:w-full" onClick={() => open(step - 1)}>
      <ArrowLeft className="size-4" aria-hidden /> Back
    </Button>
  );
  const [title, line] = TITLES[step] ?? ["You are all set", "Everything is in place. Outbound works from here, and you stay in charge."];
  /** The step's page: its guide beside its controls on a wide screen, above them on a small one. */
  const page = (guide: GuideText, children: ReactNode) => (
    <div className="grid min-w-0 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
      <div className="min-w-0 xl:sticky xl:top-22 xl:order-2">
        <Guide steps={SEEKER_STEPS} step={step} done={progress.done} {...guide} />
      </div>
      <div className="min-w-0 space-y-5">{children}</div>
    </div>
  );
  return (
    <Frame finished={step === ALL_DONE} progress={done / SEEKER_STEPS.length} stepLabel={step > SEEKER_STEPS.length ? "All steps done" : `Step ${step} of ${SEEKER_STEPS.length}`}>
      <div className="mx-auto grid max-w-[1440px] items-start gap-6 px-4 py-8 sm:px-6 lg:grid-cols-[230px_minmax(0,1fr)]">
        <StepNav step={step} progress={progress} onOpen={open} />
        <main className="min-w-0">
          <div key={step} className="animate-rise">
            <header className="mb-6">
              <p className="text-body font-semibold text-primary">{step > SEEKER_STEPS.length ? "Setup done" : `Step ${step} of ${SEEKER_STEPS.length} · ${SEEKER_STEPS[step - 1]}`}</p>
              <h1 ref={heading} tabIndex={-1} className="mt-1 text-[1.75rem] leading-9 font-semibold tracking-tight text-ink outline-none">
                {title}
              </h1>
              <p className="mt-1.5 max-w-[65ch] text-body text-muted">{line}</p>
            </header>
            {step === 2 && <AboutYou page={page} profile={profile} onNext={() => open(3)} />}
            {step === 3 && <YourProfile page={page} profile={profile} back={back} onSources={() => open(2)} onNext={() => open(4)} />}
            {step === 4 && <WhatYouWant page={page} back={back} onNext={() => open(5)} />}
            {step === 5 && <First page={page} back={back} done={progress.done(5)} onNext={() => open(6)} />}
            {step === 6 && <Mailbox page={page} back={back} done={progress.done(6)} onNext={finish} />}
            {step === ALL_DONE && <AllSet page={page} />}
          </div>
        </main>
      </div>
    </Frame>
  );
}

type Page = (guide: GuideText, children: ReactNode) => ReactNode;

/** The steps as a list to jump between. On a small screen the guide already shows them. */
function StepNav({ step, progress, onOpen }: { step: number; progress: SeekerProgress; onOpen: (step: number) => void }) {
  return (
    <nav aria-label="Setup steps" data-tour="onboarding-steps" className="card hidden p-3 lg:sticky lg:top-22 lg:block">
      <ol className="space-y-1">
        {SEEKER_STEPS.map((name, i) => {
          const n = i + 1;
          const here = n === step;
          const body = (
            <>
              <span className={cx("flex size-7 shrink-0 items-center justify-center rounded-full text-small font-bold", progress.done(n) ? "bg-good-soft text-good" : here ? "bg-primary text-primary-ink" : "bg-surface-3 text-ink-2")}>
                {progress.done(n) ? <Check className="size-4" aria-label="Done:" /> : n}
              </span>
              <span className={cx("text-body", here ? "font-semibold text-ink" : "text-ink-2")}>{name}</span>
            </>
          );
          const row = "flex w-full items-center gap-3 rounded-xl px-2.5 py-2.5 text-left";
          return (
            <li key={name}>
              {n === 1 ? (
                <span className={row}>{body}</span>
              ) : (
                <button type="button" aria-current={here ? "step" : undefined} onClick={() => onOpen(n)} className={cx("press transition-colors", row, here ? "bg-primary-soft" : "hover:bg-surface-2")}>
                  {body}
                </button>
              )}
            </li>
          );
        })}
      </ol>
      <p className="mt-2 flex gap-2 border-t border-line px-2 pt-3 text-body text-muted">
        <ShieldCheck className="mt-0.5 size-4 shrink-0 text-good" aria-hidden /> What you save is kept.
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

function AboutYou({ page, profile, onNext }: { page: Page; profile: SeekerProfileState; onNext: () => void }) {
  const sources = useSources();
  const view = sources.data;
  const reading = useIsMutating({ mutationKey: ["candidate-source"] }) > 0;
  const failed = view?.sources.find((s) => s.error);
  const draft = () => {
    profile.draft.mutate();
    onNext();
  };
  return page(
    {
      value: ["A profile drafted from your own work, so you do not start from a blank page.", "You check every line before any note uses it."],
      state: reading ? "waiting" : failed && !view?.ready ? "failed" : undefined,
      now: reading ? "Wait while we read what you added. You can add another meanwhile." : view?.ready ? "Press Draft my profile." : failed ? `Fix or remove the source we could not read, or add another. ${sourcesLine(view!)}` : "Add two of these four: résumé, GitHub, website, LinkedIn.",
      then: view?.ready ? "A model writes a draft from what you added. You can also add more first." : "With two added, a model can draft your profile.",
    },
    <>
      {sources.isError && <Problem error={sources.error} />}
      {!view && !sources.isError && <Skeleton shape="cards" rows={4} />}
      {view && (
        <>
          <SourceCards view={view} />
          <div className="flex flex-wrap items-center justify-between gap-4">
            <p role="status" className="flex items-center gap-2.5 text-body font-medium text-ink">
              <span aria-hidden className={cx("size-2 rounded-full", view.ready ? "bg-good-dot" : "bg-attention-dot")} />
              {sourcesLine(view)}
            </p>
            <div className="flex flex-wrap gap-3 max-sm:w-full">
              {profile.confirmedAt && (
                <Button variant="secondary" size="lg" className="max-sm:w-full" onClick={onNext}>
                  Keep my profile
                </Button>
              )}
              <Button size="lg" disabled={!view.ready} className="max-sm:w-full" onClick={draft}>
                Draft my profile <ArrowRight className="size-4" aria-hidden />
              </Button>
            </div>
          </div>
        </>
      )}
    </>,
  );
}

function YourProfile({ page, profile, back, onSources, onNext }: { page: Page; profile: SeekerProfileState; back: ReactNode; onSources: () => void; onNext: () => void }) {
  const ready = useSources().data?.ready ?? true;
  const why = whyNot(profile) ?? profile.draft.error?.message;
  const value = ["One profile that every note draws on, so your notes agree with each other.", "Only what you confirm here is used."];
  if (!ready)
    return page(
      { value, now: "Add at least two sources first.", then: "Then a model can draft this, and you can save it.", action: <Button onClick={onSources}>Go to About you</Button> },
      <Footer back={back} />,
    );
  return page(
    {
      value,
      state: profile.draft.isPending ? "waiting" : why ? "failed" : undefined,
      now: profile.draft.isPending ? "Wait while a model reads your sources. Nothing is needed from you." : why ? `${why} Fill in the form yourself.` : "Read every line, correct what is wrong, tick the box and save.",
      then: profile.draft.isPending ? "The draft appears in the form. Then you check it." : "Saving confirms your profile. After that comes step 4, What you want.",
    },
    <>
      <DraftNote p={profile} ready={ready} />
      {profile.draft.isPending ? <Skeleton rows={8} className="card p-5" /> : <ProfileForm p={profile} saveLabel="Save my profile" onSaved={onNext} footer={back} />}
    </>,
  );
}

function WhatYouWant({ page, back, onNext }: { page: Page; back: ReactNode; onNext: () => void }) {
  const s = useJobSearch();
  const shown = s.ready && (s.saving || s.brief.isIdle || s.brief.isSuccess || s.brief.isError);
  const ready = s.ready && !s.saving;
  return page(
    {
      value: ["Outbound looks only for companies that match what you say here.", "It writes to the job titles you choose, best first."],
      state: s.saving ? "waiting" : s.save.error ? "failed" : undefined,
      now: s.saving ? "Wait while your job search is saved and written up." : s.save.error ? "Your job search was not saved. Correct what the message says and save again." : ready ? "Read What we will look for, then continue." : "Pick a starting point or fill in the form, then save it.",
      then: ready ? "After that comes step 5, First companies." : "You then see what Outbound will look for, before any search starts.",
    },
    <>
      <WantForm s={s} saveLabel={s.ready ? "Save changes" : "Save my job search"} footer={back} />
      {shown && <BriefView search={s.search} busy={s.saving} error={s.brief.error} />}
      {s.ready && (
        <Footer back={null}>
          <Button size="lg" disabled={s.saving} className="max-sm:w-full" onClick={onNext}>
            Looks right, continue <ArrowRight className="size-4" aria-hidden />
          </Button>
        </Footer>
      )}
    </>,
  );
}

function First({ page, back, done, onNext }: { page: Page; back: ReactNode; done: boolean; onNext: () => void }) {
  const f = useFirstSearch({ showLast: true });
  const stopped = Boolean(f.run && !f.live && f.run.status !== "succeeded");
  const found = f.added > 0 || done;
  return page(
    {
      value: ["Companies that fit your job search, each with the reason.", "For each one: research, the right person and their work address, then a short note for you to check."],
      state: f.live ? "waiting" : stopped ? "failed" : undefined,
      now: f.live ? `${searchLine(f)} Nothing is needed from you, so you can connect your mailbox meanwhile.` : stopped ? searchLine(f) : found ? "Continue to your mailbox." : f.run ? "Search again, add your own companies, or make your job search wider." : "Start a search, or add a company you already like.",
      then: f.live || found ? "Each company is researched next. Notes to check appear under Notes ready as they are written." : "Companies that fit are added and researched on their own.",
    },
    <>
      <FirstCompanies f={f} />
      {f.waitingOn && f.auto.data && <p className="text-body text-muted">After this, Outbound looks for more by itself, {f.auto.data.per_day === 1 ? "once" : `${f.auto.data.per_day} times`} a day. Change it under Settings, Limits and budget.</p>}
      <Footer back={back}>
        <Button size="lg" variant={found || f.live ? "primary" : "secondary"} className="max-sm:w-full" onClick={onNext}>
          {found || f.live ? "Next: your mailbox" : "Do this later"} <ArrowRight className="size-4" aria-hidden />
        </Button>
      </Footer>
    </>,
  );
}

function Mailbox({ page, back, done, onNext }: { page: Page; back: ReactNode; done: boolean; onNext: () => void }) {
  return page(
    {
      value: ["Notes you approve are saved as drafts in your own mailbox.", "You read them there and press send. Outbound sends nothing itself."],
      now: done ? "Your mailbox is connected. Finish setup." : "Connect the mailbox you want to write from.",
      then: done ? "Then go to Today to see what is ready." : "You can do this later. Until then, notes you approve wait here.",
    },
    <>
      <Mailboxes />
      <Footer back={back}>
        <Button size="lg" variant={done ? "primary" : "secondary"} className="max-sm:w-full" onClick={onNext}>
          {done ? "Finish setup" : "Do this later"} <ArrowRight className="size-4" aria-hidden />
        </Button>
      </Footer>
    </>,
  );
}

function AllSet({ page }: { page: Page }) {
  return page(
    {
      value: ["Outbound finds companies that fit you and the work address of the right person there.", "It writes a short note, with a proof-of-work page when there is something real to show. You check both.", "It saves the note as a draft in your own mailbox. It sends nothing itself."],
      now: "Open Today.",
      then: "It shows what is ready, what is being worked on and what needs you.",
    },
    <div className="card p-6">
      <h2 className="text-heading font-semibold text-ink">What happens next</h2>
      <ol className="mt-4 space-y-4">
        {[
          ["Companies are found and checked", "Only the ones that fit your job search are added."],
          ["Each one is researched", "Outbound looks for the right person and checks their work address."],
          ["A note is written", "It appears under Notes ready. Read it, change it, approve it or leave it."],
          ["An approved note becomes a draft", "It is saved in your mailbox. You press send."],
        ].map(([head, body], i) => (
          <li key={head} className="flex gap-4">
            <span aria-hidden className="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary-soft text-body font-bold text-primary">
              {i + 1}
            </span>
            <div>
              <p className="text-body font-semibold text-ink">{head}</p>
              <p className="text-body text-muted">{body}</p>
            </div>
          </li>
        ))}
      </ol>
      <Link to="/" className={buttonClass("primary", "lg", "mt-6 max-sm:w-full")}>
        Go to Today <ArrowRight className="size-4" aria-hidden />
      </Link>
    </div>,
  );
}
