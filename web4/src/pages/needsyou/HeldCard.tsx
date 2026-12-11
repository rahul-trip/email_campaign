import { Link } from "@tanstack/react-router";
import { AlertTriangle, MessageSquare, RefreshCw, Shield } from "lucide-react";
import { useState } from "react";
import { client, ok } from "../../api/client";
import { describeHold } from "../../lib/status";
import { useKind } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { Button, buttonClass } from "../../ui/core";
import type { Row } from "../records/data";
import { findEmailAgain, nextTry, POLICY_HOLDS, releaseHold, useAct } from "./act";
import { NeedCard, textButton, type PillDef } from "./parts";
import { ResumeAt } from "./ResumeAt";
import { SkipRule } from "./SkipRule";

export type Ask = (question: { title: string; body: string; label: string; run: () => Promise<unknown>; done: string }) => void;

type Props = {
  company: Row;
  readOnly: boolean;
  /** Holds `compliance.write`: may skip the country rule. */
  canSkip: boolean;
  /** Automatic work is stopped: nothing goes on, or is tried again, by itself. */
  stopped: boolean;
  resumeOpen: boolean;
  onResume: (open: boolean) => void;
  ask: Ask;
};

/** A held record: why it waits and the one thing that moves it. */
export function HeldCard({ company: c, readOnly, canSkip, stopped, resumeOpen, onResume, ask }: Props) {
  const { mode, words } = useMode();
  const kind = useKind();
  const act = useAct();
  const [skipping, setSkipping] = useState(false);
  const hold = c.hold_reason ?? "needs_operator";
  const info = describeHold(hold, kind);
  const title = c.name ?? c.domain;
  const address = mode === "job" ? "address" : "email";
  const note = mode === "job" ? "note" : "email";
  const released = stopped ? "Released. It waits until the engine starts." : "Released. It goes on shortly.";
  const policy = c.policy_decision as { hold_reason?: string; reasons?: string[] } | null;
  const suggestion = (c.research as { country_suggestion?: { code: string; evidence: string } | null } | null)?.country_suggestion;

  const release = (body: string) => () => ask({ title: `Release ${title}?`, body, label: "Release", done: released, run: () => releaseHold(c.id) });
  const find = (
    <Button size="sm" busy={act.isPending} onClick={() => act.mutate({ run: () => findEmailAgain([c.id]), done: `Looking for the ${address} again.` })}>
      Find {address} again
    </Button>
  );
  const skipLink = canSkip && (
    <button type="button" className={textButton} aria-expanded={skipping} onClick={() => setSkipping((v) => !v)}>
      Skip the country rule for this {words.record.toLowerCase()}
    </button>
  );

  let pill: PillDef = { icon: AlertTriangle, label: info.label, tone: "attention" };
  let why = info.why || `${info.label}.`;
  let extra: string | undefined;
  let actions: React.ReactNode = null;

  if (hold === "needs_operator") {
    pill = { icon: AlertTriangle, label: "Needs check", tone: "attention" };
    why = "The engine stopped and needs you to say where to go on.";
    // Only say it was the country rule when the record's own rule decision says so.
    if (policy?.hold_reason === "needs_operator") extra = info.why;
    actions = (
      <>
        {!resumeOpen && (
          <Button size="sm" onClick={() => onResume(true)}>
            Resume…
          </Button>
        )}
        {skipLink}
      </>
    );
  } else if (POLICY_HOLDS.has(hold)) {
    pill = { icon: Shield, label: "Held: country rule", tone: "attention" };
    actions = (
      <>
        {hold === "country_unknown" && suggestion && (
          <Button size="sm" onClick={() => ask({ title: `Use ${suggestion.code} for ${title}?`, body: `Suggested from the research: ${suggestion.evidence}. It is a suggestion, not proof. The hold is released.`, label: `Use ${suggestion.code} and release`, done: `Country set. ${released}`, run: async () => { await ok(client.PATCH("/api/companies/{company_id}", { params: { path: { company_id: c.id } }, body: { row_version: c.row_version, country_code: suggestion.code } })); return releaseHold(c.id); } })}>
            Use {suggestion.code} and release
          </Button>
        )}
        {hold !== "country_unknown" && (
          <Link to="/leads/$companyId" params={{ companyId: c.id }} hash="add-person" className={buttonClass("secondary", "sm")}>
            Add a person who agreed
          </Link>
        )}
        <Button size="sm" onClick={release(`The rule is checked again. If nothing has changed since it was held, the release is refused and the ${words.record.toLowerCase()} stays held.`)}>
          Release
        </Button>
        {skipLink}
      </>
    );
  } else if (hold === "linkedin_contacted") {
    pill = { icon: MessageSquare, label: "Messaged on LinkedIn", tone: "neutral" };
    why = `You messaged someone there on LinkedIn; the ${note} waits until you release it.`;
    actions = (
      <Button size="sm" onClick={release(`The ${address} step runs again, then writing starts and knows you already wrote on LinkedIn.`)}>
        Release
      </Button>
    );
  } else if (hold === "catch_all_resolving") {
    pill = { icon: RefreshCw, label: "Checking the address", tone: "working" };
    why = "The mail server accepts every address, so it is being checked another way (1 to 3 days).";
    extra = stopped ? "No automatic try while the engine is stopped." : c.next_action_at ? `Next automatic try: ${nextTry(c.next_action_at)}` : undefined;
    actions = (
      <button type="button" className={textButton} disabled={act.isPending} onClick={() => act.mutate({ run: () => findEmailAgain([c.id]), done: `Looking for the ${address} again.` })}>
        Find {address} again
      </button>
    );
  } else if (hold === "catch_all_unverified") {
    pill = { icon: AlertTriangle, label: "Address not proven", tone: "attention" };
    why = "This address can't be verified, so a message to it might bounce.";
    actions = (
      <>
        {c.has_linkedin ? (
          <Link to="/linkedin" search={{ company: c.id } as never} className={buttonClass("secondary", "sm")}>
            Use LinkedIn path
          </Link>
        ) : (
          find
        )}
        <button type="button" className={textButton} onClick={release("The hold is released and the step that held it runs again. If nothing has changed it may be held again.")}>
          Release
        </button>
      </>
    );
  } else {
    // A hold this page does not know yet: open it, rather than guess what releasing would do.
    actions = (
      <Link to="/leads/$companyId" params={{ companyId: c.id }} className={buttonClass("secondary", "sm")}>
        Open {words.record.toLowerCase()}
      </Link>
    );
  }

  return (
    <NeedCard company={c} pill={pill} why={why} note={extra} actions={readOnly ? null : actions}>
      {!readOnly && hold === "needs_operator" && resumeOpen && <ResumeAt company={c} done={released} onCancel={() => onResume(false)} />}
      {!readOnly && skipping && canSkip && <SkipRule company={c} onClose={() => setSkipping(false)} />}
    </NeedCard>
  );
}
