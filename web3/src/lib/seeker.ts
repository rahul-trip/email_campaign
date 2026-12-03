/** A job seeker's setup: its six steps, and where the person is, judged only from what the server has saved. */
import type { Schemas } from "../api/client";

/** In order. The first is making the workspace, so it is always done inside one. */
export const SEEKER_STEPS = ["Your workspace", "About you", "Your profile", "What you want", "First companies", "Mailbox"];

/** What the server's setup list must say is ok for each step, from step 2. */
const NEEDS: string[][] = [["sources"], ["profile", "signature"], ["campaign"], ["leads"], ["mailbox"]];

/** Mail anyone can sign up for. Its provider looks after the sending domain, so there is nothing to set up. */
const FREE_MAIL = /^((gmail|googlemail|outlook|hotmail|live|icloud|yahoo)\.com|proton\.me|gmx\.[a-z.]+)$/i;
export const isFreeMail = (domain: string) => FREE_MAIL.test(domain);

export type SeekerProgress = {
  /** Whether step n (from 1) is done. */
  done: (step: number) => boolean;
  /** The first step not done, from 2; 7 when all are. */
  next: number;
};

export function seekerProgress(items: Schemas["SetupItemOut"][]): SeekerProgress {
  const ok = new Set(items.filter((i) => i.status === "ok").map((i) => i.key));
  const done = (step: number) => step === 1 || (NEEDS[step - 2]?.every((key) => ok.has(key)) ?? false);
  return { done, next: [2, 3, 4, 5, 6].find((n) => !done(n)) ?? 7 };
}

/** The one thing to do now for a step that is not done, as the gate and Today say it. */
export const SEEKER_NEXT: Record<number, { now: string; then: string }> = {
  2: { now: "Add two of these: résumé, GitHub, website, LinkedIn.", then: "After that, a model drafts your profile and you check it." },
  3: { now: "Check your profile and confirm it.", then: "No note is written until you do." },
  4: { now: "Say which companies to look for and who to write to.", then: "After that, Outbound can search for companies that fit you." },
  5: { now: "Start a search, or add a company you already like.", then: "Outbound researches each company, finds the right person and writes a note for you to check." },
  6: { now: "Connect your mailbox.", then: "Notes you approve are saved there as drafts. You press send." },
};
