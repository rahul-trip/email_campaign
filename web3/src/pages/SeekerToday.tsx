/** The guide at the top of a job seeker's Today: the next setup step, and once all are done what is ready, waiting or needs them. */
import { Link } from "@tanstack/react-router";
import { ArrowRight, Check } from "lucide-react";
import type { Schemas } from "../api/client";
import { SEEKER_NEXT, SEEKER_STEPS, seekerProgress } from "../lib/seeker";
import { buttonClass } from "../ui/core";
import { Guide } from "../ui/Guide";

const companies = (n: number) => `${n} ${n === 1 ? "company" : "companies"}`;

type Counts = { review: number; attention: number; working: number; linkedin: number };

export function SeekerToday({ items, counts, searching, viewing }: { items: Schemas["SetupItemOut"][]; counts: Counts; searching: boolean; viewing: boolean }) {
  const { next: step, done } = seekerProgress(items);
  const next = SEEKER_NEXT[step];
  if (!next) return <Everyday counts={counts} searching={searching} />;
  const waiting = step === 5 && searching;
  return (
    <Guide
      steps={SEEKER_STEPS}
      step={step}
      done={done}
      value={["Outbound finds companies that fit you, and the work address of the right person there.", "It writes a short note for you to check. You send it yourself."]}
      state={waiting ? "waiting" : undefined}
      now={waiting ? "Outbound is searching for companies. Nothing is needed from you." : next.now}
      then={next.then}
      action={
        !viewing && (
          <Link to="/onboarding" className={buttonClass("primary")}>
            Continue setup <ArrowRight className="size-4" aria-hidden />
          </Link>
        )
      }
    />
  );
}

/** Once setup is done: what is ready, waiting and needs them, and one line for the six finished steps. */
function Everyday({ counts: { review, linkedin, attention, working }, searching }: { counts: Counts; searching: boolean }) {
  const ready = [review && `${review} ${review === 1 ? "note" : "notes"} ready`, linkedin && `${linkedin} LinkedIn ${linkedin === 1 ? "message" : "messages"} ready`, working && `${companies(working)} being worked on`, attention && `${attention} ${attention === 1 ? "needs" : "need"} you`].filter(Boolean).join(", ");
  const to = review ? (["/review", "Read the notes"] as const) : linkedin ? (["/linkedin", "Open LinkedIn ready"] as const) : attention ? (["/attention", "Open Failed companies"] as const) : working || searching ? (["/leads", "See your companies"] as const) : (["/runs", "Start a search"] as const);
  const waiting = !review && !linkedin && !attention && (working > 0 || searching);
  return (
    <div className="[&>section]:mb-2">
      <Guide
        compact
        value="Notes to the right person at companies that fit you. What you approve is saved as a draft in your mailbox."
        progress={ready || (searching ? "A search is running" : "Nothing is ready yet")}
        state={waiting ? "waiting" : undefined}
        now={
          review
            ? `Read ${review === 1 ? "it" : "each one"}, then approve it or change it.`
            : linkedin
              ? `Read ${linkedin === 1 ? "it" : "each one"} and send it yourself.`
              : attention
                ? "Look at why, then retry or leave them."
                : waiting
                  ? "Nothing is needed from you."
                  : "Start a search, or add a company you like."
        }
        // With notes ready, "Start reviewing" below is the one main button.
        action={
          !review && <Link to={to[0]} className={buttonClass(waiting ? "secondary" : "primary")}>
            {to[1]} <ArrowRight className="size-4" aria-hidden />
          </Link>
        }
      />
      <p className="flex items-center gap-2 px-1 text-body text-muted">
        <Check className="size-4 shrink-0 text-good" aria-hidden /> Setup done.
        <Link to="/settings" search={{ tab: "setup" }} className="font-semibold text-primary hover:underline">
          Review it
        </Link>
      </p>
    </div>
  );
}
