import { useEffect, useState } from "react";

/**
 * What the Review page keeps on this device: a person's unsaved edit of each draft (so a reload or a
 * dropped connection loses nothing) and the drafts they skipped for now. Storage can be refused
 * (private windows), so every call says whether it worked and the page never depends on it.
 */
const DRAFT = (id: string) => `web4.review.draft.${id}`;
const SKIPPED = "web4.review.skipped";

export function readDraft(id: string): string | null {
  try {
    return localStorage.getItem(DRAFT(id));
  } catch {
    return null;
  }
}

/** True when the text was kept on this device. An empty value clears it. */
export function writeDraft(id: string, text: string | null): boolean {
  try {
    if (text === null) localStorage.removeItem(DRAFT(id));
    else localStorage.setItem(DRAFT(id), text);
    return true;
  } catch {
    return false;
  }
}

export function readSkipped(): string[] {
  try {
    return JSON.parse(sessionStorage.getItem(SKIPPED) ?? "[]") as string[];
  } catch {
    return [];
  }
}

export function writeSkipped(ids: string[]) {
  try {
    sessionStorage.setItem(SKIPPED, JSON.stringify(ids));
  } catch {
    // the skip then lasts until the page is reloaded
  }
}

/** Is the window at least this wide? Tailwind's `lg` is 64rem. */
export function useWide(query = "(min-width: 64rem)"): boolean {
  const [wide, setWide] = useState(() => window.matchMedia(query).matches);
  useEffect(() => {
    const media = window.matchMedia(query);
    const change = () => setWide(media.matches);
    media.addEventListener("change", change);
    return () => media.removeEventListener("change", change);
  }, [query]);
  return wide;
}

export type Term = { text: string; kind: "cited" | "unsupported" };

const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/**
 * The name a note would use for a profile item: a title like "PebbloSafeLoader: a safe loader for
 * LangChain" or "Acme (open source)" is named by its part before the colon, dash or bracket.
 */
export const shortName = (title: string) => title.split(/\s*(?::|\s[—–-]\s|\()\s*/)[0]!.trim();

/** First words of a title that name nothing on their own. */
const PLAIN_WORDS = new Set("added automated built building contributed created data designed developed first improved internal launched maintained migrated open personal project real reduced safe scaled shipped simple source system team their this with wrote your".split(" "));

/**
 * The names a note may use for an item: its title, its short name, and the product word that leads a
 * longer name ("Pebblo" for "Pebblo Safe Loader" or "PebbloSafeLoader").
 */
export function namesFor(title: string): string[] {
  const short = shortName(title);
  const first = short.split(/\s+/)[0]!;
  const hump = first.match(/^\p{Lu}\p{Ll}{3,}(?=\p{Lu})/u)?.[0];
  const lead = [first, hump].filter((w): w is string => !!w && w.length >= 4 && /^\p{Lu}/u.test(w) && !PLAIN_WORDS.has(w.toLowerCase()));
  return [...new Set([title.trim(), short, ...lead])].filter((n) => n.length >= 3);
}

/** Whether the note names this profile item by any of its names, any case, as whole words. */
export function namedIn(text: string, title: string): boolean {
  return namesFor(title).some((n) => new RegExp(`(^|[^\\p{L}\\p{N}])${esc(n)}($|[^\\p{L}\\p{N}])`, "iu").test(text));
}

/** The note split so cited terms (from the profile) and unsupported claims can be marked. */
export function splitTerms(text: string, terms: Term[]): { text: string; kind: Term["kind"] | null }[] {
  const useful = terms.filter((t) => t.text.trim().length >= 3).sort((a, b) => b.text.length - a.text.length);
  if (!useful.length) return [{ text, kind: null }];
  const pattern = new RegExp(`(${useful.map((t) => t.text.trim().replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "gi");
  return text
    .split(pattern)
    .filter(Boolean)
    .map((part) => ({ text: part, kind: useful.find((t) => t.text.trim().toLowerCase() === part.toLowerCase())?.kind ?? null }));
}

/** The note's text before the opt-out line, and the line itself (it cannot be edited away). */
export function splitFooter(text: string): { head: string; tail: string } {
  const m = text.match(/^([\s\S]*?)(\n\n-- ?\n[\s\S]*)$/);
  return m ? { head: m[1]!, tail: m[2]! } : { head: text, tail: "" };
}

/**
 * The note without the sentences that say `claim`, and nothing else changed: the greeting, the
 * paragraphs, the line breaks and an address on its own line stay as they were. Null when no
 * sentence says it.
 */
export function removeSentence(text: string, claim: string): string | null {
  const needle = claim.toLowerCase();
  const out: string[] = [];
  let found = false;
  let gap = false; // a whole line has just gone: do not leave two blank lines where it stood
  for (const line of text.split("\n")) {
    // Sentences at the even places, the spaces between them at the odd ones. "U.K." and "e.g." end nothing.
    const parts = line.split(/(?<=[.!?]["'’”)]*)(?<!\b(?:[A-Z]|e\.g|i\.e)\.)(\s+)/);
    let kept = "";
    let dropped = false;
    for (let i = 0; i < parts.length; i += 2) {
      const sentence = parts[i]!;
      if (sentence.toLowerCase().includes(needle) && !/^\s*\S+:\/\/\S+\s*$/.test(sentence)) dropped = found = true;
      else if (sentence) kept += (kept ? parts[i - 1] : "") + sentence;
    }
    if (dropped && !kept.trim()) {
      gap = true;
      continue;
    }
    if (gap && !line.trim() && !out.at(-1)?.trim()) continue;
    gap = false;
    out.push(dropped ? kept : line);
  }
  if (gap) while (out.length && !out.at(-1)!.trim()) out.pop();
  return found ? out.join("\n") : null;
}

/** The score's two parts, counted as the server counts them (outbound/domain/qualification.py). */
export function scoreParts(research: { [key: string]: unknown } | null | undefined): { must: number; signals: number } | null {
  const q = research?.qualification as { criteria?: { kind?: string; verdict?: string; weight?: number }[] } | undefined;
  const all = q?.criteria ?? [];
  const musts = all.filter((c) => c.kind === "must_have");
  const total = musts.reduce((n, c) => n + (c.weight ?? 1), 0);
  if (!all.length) return null;
  const met = musts.filter((c) => c.verdict === "met").reduce((n, c) => n + (c.weight ?? 1), 0);
  const unknown = musts.filter((c) => c.verdict === "unknown").reduce((n, c) => n + (c.weight ?? 1), 0);
  const must = total ? Math.floor((80 * (met + unknown / 2)) / total + 0.5) : 60;
  const signals = Math.min(20, 10 * all.filter((c) => c.kind === "signal" && c.verdict === "met").length);
  return { must, signals };
}

/** Pages a person opened in this tab, so "See the page first" asks once per draft. */
export const pagesSeen = new Set<string>();

/**
 * Put a page's address back in the note where the engine wrote it: just before the line that came
 * after it in the written note. Null when that line is gone too, so there is nowhere sure to put it.
 */
export function putBack(address: string, written: string, text: string): string | null {
  const next = written.split(address)[1]?.trim().split("\n")[0];
  const at = next ? text.lastIndexOf(`\n${next}`) : -1;
  return at < 0 ? null : `${text.slice(0, at).trimEnd()}\n\n${address}\n\n${text.slice(at + 1)}`;
}

/** The note without the address: its own line goes, or, inside a sentence, just the address. */
export function takeOut(address: string, text: string): string {
  const lines = text.split("\n");
  const kept = lines.some((line) => line.trim() === address) ? lines.filter((line) => line.trim() !== address) : lines.map((line) => line.replaceAll(address, "").replace(/ {2,}/g, " "));
  return kept.join("\n").replace(/\n{3,}/g, "\n\n");
}

export type DiffPart = { value: string; kind: "same" | "added" | "removed" };

/**
 * A word-level diff of a person's edit: the longest common run of words is kept, the rest is marked
 * added or removed. Whitespace rides with the word before it. Notes are short, so the plain
 * table (words × words) is cheap; a very long text falls back to "all removed, all added".
 */
export function wordDiff(before: string, after: string): DiffPart[] {
  const a = before.match(/\S+\s*|\s+/g) ?? [];
  const b = after.match(/\S+\s*|\s+/g) ?? [];
  const key = (t: string) => t.trimEnd();
  if (a.length * b.length > 1_000_000) return [{ value: before, kind: "removed" }, { value: after, kind: "added" }].filter((p) => p.value) as DiffPart[];
  const n = a.length;
  const m = b.length;
  // lcs[i][j]: length of the common run of a[i..] and b[j..], kept in one flat array.
  const lcs = new Uint16Array((n + 1) * (m + 1));
  const at = (i: number, j: number) => i * (m + 1) + j;
  for (let i = n - 1; i >= 0; i--)
    for (let j = m - 1; j >= 0; j--) lcs[at(i, j)] = key(a[i]!) === key(b[j]!) ? lcs[at(i + 1, j + 1)]! + 1 : Math.max(lcs[at(i + 1, j)]!, lcs[at(i, j + 1)]!);
  const parts: DiffPart[] = [];
  const push = (value: string, kind: DiffPart["kind"]) => {
    const last = parts.at(-1);
    if (last?.kind === kind) last.value += value;
    else parts.push({ value, kind });
  };
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (key(a[i]!) === key(b[j]!)) {
      push(b[j]!, "same");
      i++;
      j++;
    } else if (lcs[at(i + 1, j)]! >= lcs[at(i, j + 1)]!) push(a[i++]!, "removed");
    else push(b[j++]!, "added");
  }
  while (i < n) push(a[i++]!, "removed");
  while (j < m) push(b[j++]!, "added");
  return parts;
}

/** How many words a diff added and removed. */
export const diffCount = (parts: DiffPart[]) => ({
  added: parts.filter((p) => p.kind === "added").reduce((n, p) => n + wordCountOf(p.value), 0),
  removed: parts.filter((p) => p.kind === "removed").reduce((n, p) => n + wordCountOf(p.value), 0),
});
const wordCountOf = (text: string) => (text.trim() ? text.trim().split(/\s+/).length : 0);
