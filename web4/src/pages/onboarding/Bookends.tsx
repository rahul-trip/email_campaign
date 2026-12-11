/**
 * The two screens around the five steps (design 95): Welcome, before step 1 for a person starting
 * fresh, and "You're all set", after the last step. Both are full screen, in both modes.
 */
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ArrowRight, Building2, Check, MessageSquare, PenLine, ShieldCheck } from "lucide-react";
import { useState, type ReactNode } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { recordNudge, useChatAppsOpen } from "../../lib/chatApps";
import { useMode } from "../../mode/ModeContext";
import type { Words } from "../../mode/dictionary";
import { Block, Button, Card, buttonClass } from "../../ui/core";
import { OnboardingTopBar, type StepDef } from "./Frame";
import { senderOf, useMailboxes } from "./Mailbox";

function Page({ finishLater, children }: { finishLater: boolean; children: ReactNode }) {
  return (
    <div className="min-h-screen bg-bg text-ink">
      <OnboardingTopBar finishLater={finishLater} />
      <main className="mx-auto max-w-2xl px-4 py-8 sm:py-12">{children}</main>
    </div>
  );
}

// ------------------------------------------------------------------ Welcome

export function Welcome({ steps, onStart }: { steps: StepDef[]; onStart: () => void }) {
  return (
    <Page finishLater>
      <h1 className="text-page font-semibold text-ink">Welcome to Outbound</h1>
      <p className="mt-2 text-body text-muted">Five short steps. Nothing is sent until you approve it.</p>
      <ol className="mt-8 space-y-5" aria-label="The steps">
        {steps.map((s) => (
          <li key={s.id} className="flex items-start gap-4">
            <span aria-hidden className="tnum inline-flex size-7 shrink-0 items-center justify-center rounded-full border border-line bg-surface text-label font-semibold text-ink-2">
              {s.id}
            </span>
            <div className="min-w-0">
              <div className="text-heading font-semibold text-ink">
                <span className="sr-only">Step {s.id}: </span>
                {s.name}
              </div>
              {s.about && <p className="mt-0.5 text-body text-muted">{s.about}</p>}
            </div>
          </li>
        ))}
      </ol>
      <p className="mt-8 text-body text-ink-2">Your answers are kept on this device as you type, and saved to your workspace at each step. You can finish later.</p>
      <div className="mt-8 flex justify-end">
        <Button variant="primary" onClick={onStart} className="min-w-28">
          Start
        </Button>
      </div>
    </Page>
  );
}

// ------------------------------------------------------------------ Set up again: keep, fresh or skip

/**
 * Before a repeated setup: build on what is saved (the default), start from blank forms, or skip.
 * Nothing is deleted by any choice: a step changes only what it saves, and every save keeps what it
 * replaced as an earlier version (Settings → Earlier versions).
 */
export function Again({ busy, onChoose, onSkip, skipping }: { busy: boolean; onChoose: (mode: "keep" | "fresh") => void; onSkip: () => void; skipping: boolean }) {
  const [picked, pick] = useState<"keep" | "fresh" | null>(null);
  const choose = (mode: "keep" | "fresh") => {
    pick(mode);
    onChoose(mode);
  };
  return (
    <Page finishLater={false}>
      <h1 className="text-page font-semibold text-ink">Set up again</h1>
      <p className="mt-2 text-body text-muted">Your setup is open again. Choose how to go through it. Nothing you saved is deleted.</p>
      <div className="mt-8 space-y-3">
        <Card className="p-5">
          <h2 className="text-heading font-semibold text-ink">Keep what you have</h2>
          <p className="mt-1 text-body text-muted">Every step opens filled in with what you saved. Change only what you want; a field you leave empty keeps its saved answer.</p>
          <Button variant="primary" busy={busy && picked === "keep"} disabled={busy || skipping} onClick={() => choose("keep")} className="mt-4">
            Keep and continue
          </Button>
        </Card>
        <Card className="p-5">
          <h2 className="text-heading font-semibold text-ink">Start fresh</h2>
          <p className="mt-1 text-body text-muted">The steps open blank. What you save replaces your old answers, and the old ones stay in Settings under Earlier versions, so you can put them back.</p>
          <Button variant="secondary" busy={busy && picked === "fresh"} disabled={busy || skipping} onClick={() => choose("fresh")} className="mt-4">
            Start fresh
          </Button>
        </Card>
      </div>
      <div className="mt-6 flex justify-end">
        <Button variant="tertiary" busy={skipping} disabled={busy} onClick={onSkip}>
          Skip setup
        </Button>
      </div>
    </Page>
  );
}

// ------------------------------------------------------------------ You're all set

type Auto = Schemas["AutoDiscoveryOut"];

const every = (perDay: number) => (perDay <= 1 ? "about once a day" : `about every ${Math.round(24 / perDay)} hours`);
/** "ICP brief" keeps its capitals; "Target profile" becomes "target profile". */
const lower = (word: string) => word.replace(/^([A-Z])(?=[a-z])/, (c) => c.toLowerCase());

/** How often discovery runs, from the server's own state; or, when it is paused, why. */
function whenSentence(auto: Auto, words: Words): string {
  switch (auto.reason) {
    case "off":
      return `Automatic searches are off; turn them on in Settings, Limits.`;
    case "engine_stopped":
      return `Automatic searches wait while the engine is stopped.`;
    case "idle":
      return `Automatic searches are paused after 6 days without use, and resume on their own.`;
    case "no_campaign":
      return `Automatic searches start once your ${lower(words.criteria)} is saved.`;
    case "setup_not_done":
      return `Automatic searches start once setup is finished.`;
    case "no_credits":
      return `Automatic searches wait until you have AI credits.`;
    default:
      return `We look for ${words.records.toLowerCase()} ${every(auto.per_day)}.`;
  }
}

export function AllSet() {
  const { mode, words } = useMode();
  const chatApps = useChatAppsOpen();
  const boxes = useMailboxes();
  const auto = useQuery({ queryKey: ["auto-discovery"], queryFn: () => ok(client.GET("/api/runs/auto-discovery")) });
  const noMailbox = boxes.isSuccess && !senderOf(boxes.data);
  const messages = words.messages;

  const next: { icon: typeof Building2; text: string }[] =
    mode === "job"
      ? [
          { icon: Building2, text: "We look for companies that match your target roles" },
          { icon: PenLine, text: "We find who to write to and draft a short note" },
          { icon: ShieldCheck, text: "You approve each note before it is saved to your mailbox" },
        ]
      : [
          { icon: Building2, text: `We look for accounts that fit your ${lower(words.criteria)}` },
          { icon: PenLine, text: "We find the decision-maker, check their email and draft a short email" },
          { icon: ShieldCheck, text: "You approve each draft before it is saved to your mailbox" },
        ];

  const links: { to: string; search?: Record<string, string>; label: string }[] = [
    { to: "/campaigns", label: `Check your ${lower(words.criteria)}` },
    ...(noMailbox ? [{ to: "/settings", search: { tab: "mailboxes" }, label: "Connect a mailbox" }] : []),
  ];

  return (
    <Page finishLater={false}>
      <div className="text-center">
        <span aria-hidden className="mx-auto flex size-14 items-center justify-center rounded-full bg-good-soft text-good">
          <Check className="size-6" />
        </span>
        <h1 className="mt-4 text-page font-semibold text-ink">You're all set</h1>
        <div className="mx-auto mt-2 max-w-lg text-body text-muted" aria-live="polite">
          {auto.isPending ? (
            <Block className="mx-auto h-5 w-3/4" />
          ) : (
            <p>
              {auto.data ? `${whenSentence(auto.data, words)} ` : ""}
              {messages} wait for you in {words.toApprove}.
            </p>
          )}
        </div>
      </div>

      <Card as="section" aria-labelledby="next-title" className="mt-8 p-5 sm:p-6">
        <h2 id="next-title" className="text-heading font-semibold text-ink">
          What happens next
        </h2>
        <ul className="mt-4 space-y-3">
          {next.map(({ icon: Icon, text }) => (
            <li key={text} className="flex items-start gap-3 text-body text-ink-2">
              <Icon className="mt-0.5 size-5 shrink-0 text-accent-mode" aria-hidden />
              {text}
            </li>
          ))}
        </ul>
      </Card>

      <Card as="section" aria-labelledby="wait-title" className="mt-5 p-5 sm:p-6">
        <h2 id="wait-title" className="text-heading font-semibold text-ink">
          While you wait
        </h2>
        <ul className="mt-2 divide-y divide-line">
          {links.map((l) => (
            <li key={l.label}>
              <Link to={l.to as never} search={l.search as never} className="flex min-h-12 items-center justify-between gap-3 rounded-control py-3 text-body font-semibold text-primary hover:underline">
                {l.label}
                <ArrowRight className="size-4 shrink-0" aria-hidden />
              </Link>
            </li>
          ))}
        </ul>
      </Card>

      {chatApps && (
        <section aria-labelledby="chat-title" data-testid="onboarding-chat-apps" className="mt-5 rounded-xl border border-line bg-surface-2 px-5 py-4">
          <h2 id="chat-title" className="flex items-center gap-2 text-body font-semibold text-ink">
            <MessageSquare className="size-4 shrink-0 text-ink-2" aria-hidden />
            Ask from a chat app too
          </h2>
          <p className="mt-1 text-small text-ink-2">Connect Claude, ChatGPT or Gemini, then ask: “What needs me today?”</p>
          <Link to="/settings" search={{ tab: "chat" } as never} onClick={() => recordNudge("onboarding")} className="mt-1 inline-flex min-h-8 items-center gap-1 rounded-md text-small font-semibold text-primary hover:underline">
            Connect a chat app
            <ArrowRight className="size-3.5" aria-hidden />
          </Link>
        </section>
      )}

      <div className="mt-8 flex justify-end">
        <Link to="/" className={buttonClass("primary", "md", "min-w-32")}>
          Go to Today
        </Link>
      </div>
    </Page>
  );
}
