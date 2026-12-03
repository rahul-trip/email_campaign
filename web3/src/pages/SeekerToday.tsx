/** The guide at the top of a job seeker's Today: the next setup step, and once all are done what is ready, waiting or needs them. */
import { Link } from "@tanstack/react-router";
import { ArrowRight } from "lucide-react";
import type { Schemas } from "../api/client";
import { SEEKER_NEXT, SEEKER_STEPS, seekerProgress } from "../lib/seeker";
import { buttonClass } from "../ui/core";
import { Guide } from "../ui/Guide";

const companies = (n: number) => `${n} ${n === 1 ? "company" : "companies"}`;

export function SeekerToday({ items, counts, searching, viewing }: { items: Schemas["SetupItemOut"][]; counts: { review: number; attention: number; working: number; linkedin: number }; searching: boolean; viewing: boolean }) {
  const { next: step, done } = seekerProgress(items);
  const shared = { steps: SEEKER_STEPS, step, done };
  const next = SEEKER_NEXT[step];
  if (next) {
    const waiting = step === 5 && searching;
    return (
      <Guide
        {...shared}
        value={["Outbound finds companies that fit you, and the work address of the right person there.", "It writes a short note with a proof-of-work page. You check both, and send the note yourself."]}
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
  const { review, attention, working, linkedin } = counts;
  const state = review || linkedin || attention ? undefined : working || searching ? "waiting" : undefined;
  const now = review
    ? `${review} ${review === 1 ? "note is" : "notes are"} ready. Read ${review === 1 ? "it" : "each one"}, then approve it or change it.`
    : linkedin
      ? `${linkedin} LinkedIn ${linkedin === 1 ? "message is" : "messages are"} ready. Read ${linkedin === 1 ? "it" : "each one"} and send it yourself.`
      : attention
        ? `${companies(attention)} ${attention === 1 ? "needs" : "need"} a decision from you. Open Failed companies.`
        : working || searching
          ? "Nothing is needed from you. Outbound is working."
          : "Nothing is ready yet. Add a company, or wait for the next search.";
  const also = [
    working && `${companies(working)} ${working === 1 ? "is" : "are"} being worked on.`,
    attention && (review || linkedin) && `${companies(attention)} ${attention === 1 ? "needs" : "need"} a decision from you.`,
    review && "Approved notes are saved as drafts in your mailbox.",
  ].filter(Boolean);
  return (
    <Guide
      {...shared}
      value={["Notes to the right person at companies that fit you, each with a proof-of-work page to check.", "Approved notes are saved as drafts in your own mailbox. You press send."]}
      state={state}
      now={now}
      then={also.join(" ") || "New notes appear under Notes ready as they are written."}
      action={
        !review && !linkedin && attention ? (
          <Link to="/attention" className={buttonClass("secondary")}>
            Open Failed companies
          </Link>
        ) : undefined
      }
    />
  );
}
