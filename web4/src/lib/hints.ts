/**
 * Every tooltip's words, in one place so they can be reviewed together. A hint is one sentence of at
 * most twelve words (`src/lib/hints.test.ts` checks every entry). Nav hints are kept per kind of
 * workspace so each keeps its own words (src/mode/dictionary.ts).
 */
export const MAX_HINT_WORDS = 12;

export const hintWords = (text: string): number => text.trim().split(/\s+/).filter(Boolean).length;

/** One sentence: no sentence end before the last character. */
export const isOneSentence = (text: string): boolean => !/[.!?]\s+\S/.test(text.trim());

export const HINTS = {
  fit: "How well the company matches your search, out of 100.",
  "status.pass": "This check passed.",
  "status.fail": "This check failed.",
  "status.unknown": "We could not tell either way.",
  "status.check": "Worth a look before you go on.",
  "status.verified": "The address was checked and looks deliverable.",
  "status.working": "Still being worked on.",
  "note.grade": "Reading grade: lower is easier to read.",
  "engine.running": "The engine finds and writes on its own schedule.",
  "engine.stopped": "Nothing new is found or written until you start it.",
  "engine.stuck": "A search stopped making progress; open it to see why.",
  "engine.waiting": "Another search is running; this one starts next.",
  "engine.search": "A search is running now.",
  credits: "AI credits pay for research and writing; open your plan.",
  bell: "Notices about what the engine did.",
  add: "Add companies by hand or paste a list.",
  mailbox: "Emails cannot be sent until this is fixed.",
  copy: "Copy to the clipboard.",
  "setup.again": "Go through the setup steps again; your answers stay.",
  "nav.job./review": "Notes waiting for your yes before they go out.",
  "nav.job./attention": "Companies where the engine needs a decision from you.",
  "nav.job./runs": "Where new companies are found for you.",
  "nav.job./campaigns": "The kind of role you are looking for.",
  "nav.job./triage": "Your suggested next moves, in order.",
  "nav.job./reports": "How your search is going, in numbers.",
  "nav.job./linkedin": "Connect with relevant people on LinkedIn.",
  "nav.customer./attention": "Accounts where the engine needs a decision from you.",
  "nav.customer./runs": "Where new accounts are found for you.",
  "nav.customer./campaigns": "A description of the customers you want.",
  "nav.customer./triage": "Suggested next moves, in order.",
  "nav.customer./reports": "How your outreach is going, in numbers.",
  "nav.customer./linkedin": "Messages to send on LinkedIn.",
  "report.score": "Fit score range for this group of companies.",
  "report.number": "How many companies fall in the range.",
} as const;

export type HintKey = keyof typeof HINTS;

export const hint = (key: HintKey): string => HINTS[key];

/** The hint for a menu place, if it needs one. */
export const navHint = (mode: "job" | "customer", to: string): string | undefined => (HINTS as Record<string, string>)[`nav.${mode}.${to}`];
