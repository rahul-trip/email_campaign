/** The desk's opening paragraph, as pieces: words, and the figures that are underlined. First person, job seekers only. */
import type { Away } from "./api";

export type Piece = string | { n: number };

const noun = (n: number, one: string, many: string) => (n === 1 ? one : many);

/** Counts from the history, nothing averaged or guessed; a quiet stretch says so instead of padding. */
export function letter(a: Away): Piece[] {
  const held = a.held.reduce((sum, h) => sum + h.count, 0);
  const quiet = a.read + a.worth_your_time + a.written + held === 0;
  if (quiet) {
    return a.paused
      ? ["I am paused, so nothing has moved since you were last here. Start the engine and I carry on."]
      : ["Nothing new since you were last here. I keep watching for companies that fit."];
  }
  const out: Piece[] = ["Since you were last here I read ", { n: a.read }, ` ${noun(a.read, "company", "companies")}, found `, { n: a.worth_your_time }, " worth your time and wrote ", { n: a.written }, ` ${noun(a.written, "note", "notes")}.`];
  if (held > 0) {
    const reasons = a.held.slice(0, 2).map((h) => h.reason.replace(/[.\s]+$/, "")).join("; ");
    out.push(" ", { n: held }, ` I held back${reasons ? `: ${reasons}` : ""}.`);
  }
  if (a.paused) out.push(" I am paused right now.");
  return out;
}

/** The pieces as plain text, for a screen reader label and for tests. */
export const plain = (pieces: Piece[]) => pieces.map((p) => (typeof p === "string" ? p : String(p.n))).join("");
