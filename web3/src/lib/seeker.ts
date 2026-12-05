/** A job seeker's setup: its six steps, and where the person is, judged only from what the server has saved. */
import type { Schemas } from "../api/client";

/**
 * In order. The first is making the workspace, so it is always done inside one. A résumé is the one
 * thing asked for; everything else is suggested from it (step 3), then checked and saved once (step 4).
 */
export const SEEKER_STEPS = ["Your workspace", "Your résumé", "What we suggest", "Check and confirm", "Mailbox"];

/**
 * What the server's setup list must say is ok for each step, from step 2. Step 3 saves nothing of
 * its own: it is behind the person once the profile is confirmed, and step 4 also needs the search.
 */
const NEEDS: string[][] = [["sources"], ["profile", "signature"], ["profile", "signature", "campaign"], ["mailbox"]];

/** What each item still lacks, in a few words (the server's list says which are open). */
const MISSING: Record<string, string> = {
  sources: "add your résumé",
  profile: "not confirmed yet",
  signature: "your name is missing",
  campaign: "your job search is not saved yet",
};

/** Mail anyone can sign up for. Its provider looks after the sending domain, so there is nothing to set up. */
const FREE_MAIL = /^((gmail|googlemail|outlook|hotmail|live|icloud|yahoo)\.com|proton\.me|gmx\.[a-z.]+)$/i;
export const isFreeMail = (domain: string) => FREE_MAIL.test(domain);

export type SeekerProgress = {
  /** Whether step n (from 1) is done. */
  done: (step: number) => boolean;
  /** The first step not done, from 2; 6 when all are. */
  next: number;
  /** What step n still lacks, in a few words ("not confirmed yet"), or null. */
  missing: (step: number) => string | null;
  /**
   * A required step (Your résumé, What we suggest, Check and confirm) left open while a later step is
   * ticked, or null. Only then could a tick further on make setup look finished, so it is named.
   */
  skipped: number | null;
};

export function seekerProgress(items: Schemas["SetupItemOut"][]): SeekerProgress {
  const ok = new Set(items.filter((i) => i.status === "ok").map((i) => i.key));
  const done = (step: number) => step === 1 || (NEEDS[step - 2]?.every((key) => ok.has(key)) ?? false);
  const missing = (step: number) => {
    const open = (NEEDS[step - 2] ?? []).filter((key) => !ok.has(key));
    // The name is saved with the profile, so an unconfirmed profile is the one thing to say.
    const words = (open.includes("profile") ? ["profile"] : open).map((key) => MISSING[key]).filter(Boolean);
    return words.length ? words.join(", ") : null;
  };
  const open = [2, 3, 4].find((n) => !done(n));
  const skipped = open !== undefined && [3, 4, 5].some((n) => n > open && done(n)) ? open : null;
  return {
    done,
    next: [2, 3, 4, 5].find((n) => !done(n)) ?? 6,
    missing,
    skipped,
  };
}

/**
 * The résumé or the profile is still open and the job search is not saved: setup comes first, so
 * Today sends the person there (once per visit) and never shows the job search's form ahead of them.
 */
export const setupComesFirst = (progress: SeekerProgress) => !progress.done(4) && !(progress.done(2) && progress.done(3));

/** Whether this visit already took the person to setup; `mark` notes that it does now. Storage may be refused: then once per page load. */
const SENT = new Set<string>();
export function sentToSetup(workspaceId: string, mark = true): boolean {
  const key = `outbound.seeker.sent-to-setup.${workspaceId}`;
  let before = SENT.has(key);
  try {
    before ||= sessionStorage.getItem(key) === "1";
    if (mark) sessionStorage.setItem(key, "1");
  } catch {
    /* kept in memory only */
  }
  if (mark) SENT.add(key);
  return before;
}
