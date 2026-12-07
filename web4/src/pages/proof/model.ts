/**
 * The proof-page editor's working copy. The server's rules (outbound/api/schemas.py ProofPageEditIn,
 * outbound/domain/proof_edit.py) decide the shape: a part that is sent replaces the stored one, a
 * list is replaced whole and in the order given, a piece of work keeps its metric, "how" and link
 * unless they are sent. Only the parts that changed are sent.
 */
import type { Schemas } from "../../api/client";

export type Page = Schemas["ProofPageOut"];
export type Content = Schemas["ProofContentOut"];
export type Choices = Schemas["ProofChoicesOut"];
export type Warning = Schemas["ProofWarningOut"];
type EditIn = Schemas["ProofPageEditIn"];

export type Figure = { value: string; label: string };
export type How = { problem: string; did: string; tradeoff: string };
export type DoneDraft = {
  /** Stable key for React, never sent. */
  key: string;
  /** The item of the saved page this is (its metric, how and link are kept unless changed). */
  index?: number;
  /** A confirmed achievement from the profile, for a new item. */
  achievement?: number;
  title: string;
  text: string;
  match: string;
  metric: Figure;
  how: How;
  /** The link's address; empty means no link. */
  source: string;
};
export type Draft = {
  noticed: string;
  looking_for: string;
  ask: string;
  done: DoneDraft[];
  figures: Figure[];
  shared_tech: string[];
  record: { unit: string; items: Figure[]; source: string } | null;
  open_roles: { title: string; url: string }[];
  links: { label: string; url: string; detail: string }[];
  facts_hidden: string[];
};

export type PartKey = "noticed" | "looking_for" | "figures" | "done" | "shared_tech" | "record" | "open_roles" | "ask" | "links" | "facts_hidden";
export const PART_KEYS: PartKey[] = ["noticed", "looking_for", "figures", "done", "shared_tech", "record", "open_roles", "ask", "links", "facts_hidden"];

// ------------------------------------------------------------------ limits (ProofPageOut.limits)

type Limits = Record<string, unknown>;
/** A number from the server's limits (`limit(l, "done", "title")`), or `fallback` when absent. */
export function limit(limits: Limits | undefined, ...path: string[]): number {
  let at: unknown = limits;
  for (const key of path) at = at && typeof at === "object" ? (at as Limits)[key] : undefined;
  if (typeof at === "number") return at;
  if (at && typeof at === "object" && typeof (at as Limits).max === "number") return (at as Limits).max as number;
  return 0;
}

// ------------------------------------------------------------------ from the page, and back

const noFigure: Figure = { value: "", label: "" };

export function fromContent(c: Content): Draft {
  return {
    noticed: c.noticed,
    looking_for: c.looking_for ?? "",
    ask: c.ask ?? "",
    done: c.done.map((d, n) => ({
      key: `i${n}`,
      index: n,
      title: d.title,
      text: d.text,
      match: d.match ?? "",
      metric: d.metric ? { value: d.metric.value, label: d.metric.label } : noFigure,
      how: { problem: d.how?.problem ?? "", did: d.how?.did ?? "", tradeoff: d.how?.tradeoff ?? "" },
      source: d.source?.url ?? "",
    })),
    figures: (c.figures ?? []).map((f) => ({ value: f.value, label: f.label })),
    shared_tech: [...(c.shared_tech ?? [])],
    record: c.record ? { unit: c.record.unit, items: c.record.items.map((i) => ({ value: i.value, label: i.label })), source: c.record.source?.url ?? "" } : null,
    open_roles: (c.open_roles ?? []).map((r) => ({ title: r.title, url: r.url })),
    links: c.links.map((l) => ({ label: l.label, url: l.url, detail: l.detail ?? "" })),
    facts_hidden: [...c.facts_hidden].sort(),
  };
}

const trim = (s: string) => s.replace(/\s+/g, " ").trim();
const figure = (f: Figure) => (trim(f.value) && trim(f.label) ? { value: trim(f.value), label: trim(f.label) } : null);
const how = (h: How) => (trim(h.problem) || trim(h.did) || trim(h.tradeoff) ? { problem: trim(h.problem), did: trim(h.did), tradeoff: trim(h.tradeoff) } : null);

/** A part as the server would store it, for comparing (keys left out of comparison: React keys). */
function norm(d: Draft, part: PartKey): unknown {
  switch (part) {
    case "noticed":
    case "looking_for":
    case "ask":
      return trim(d[part]);
    case "done":
      return d.done.map((x) => [x.index ?? null, x.achievement ?? null, trim(x.title), trim(x.text), trim(x.match), figure(x.metric), how(x.how), x.source.trim()]);
    case "figures":
      return d.figures.map(figure).filter(Boolean);
    case "shared_tech":
      return d.shared_tech.map(trim).filter(Boolean);
    case "record":
      return d.record ? [trim(d.record.unit), d.record.items.map(figure).filter(Boolean), d.record.source.trim()] : null;
    case "open_roles":
      return d.open_roles.map((r) => [trim(r.title), r.url.trim()]);
    case "links":
      return d.links.map((l) => [trim(l.label), l.url.trim(), trim(l.detail)]);
    case "facts_hidden":
      return [...d.facts_hidden].sort();
  }
}

export const changedParts = (d: Draft, base: Draft): PartKey[] => PART_KEYS.filter((p) => JSON.stringify(norm(d, p)) !== JSON.stringify(norm(base, p)));

/** The PUT body: only the parts that changed, each whole. */
export function toBody(d: Draft, base: Draft, saved: Content, rowVersion: number): EditIn {
  const body: EditIn = { row_version: rowVersion };
  for (const part of changedParts(d, base)) {
    switch (part) {
      case "noticed":
      case "looking_for":
      case "ask":
        body[part] = trim(d[part]);
        break;
      case "done":
        body.done = d.done.map((x) => {
          const old = x.index !== undefined ? base.done[x.index] : undefined;
          const item: NonNullable<EditIn["done"]>[number] = { title: trim(x.title), text: trim(x.text), match: trim(x.match) };
          if (x.index !== undefined) item.index = x.index;
          if (x.achievement !== undefined) item.achievement = x.achievement;
          if (!old || JSON.stringify(figure(old.metric)) !== JSON.stringify(figure(x.metric))) item.metric = figure(x.metric);
          if (!old || JSON.stringify(how(old.how)) !== JSON.stringify(how(x.how))) item.how = how(x.how);
          if ((old?.source ?? "") !== x.source.trim()) item.source = x.source.trim() ? { url: x.source.trim() } : null;
          return item;
        });
        break;
      case "figures":
        body.figures = d.figures.map(figure).filter((f): f is Figure => f !== null);
        break;
      case "shared_tech":
        body.shared_tech = d.shared_tech.map(trim).filter(Boolean);
        break;
      case "record": {
        const items = d.record?.items.map(figure).filter((f): f is Figure => f !== null) ?? [];
        const source = recordSource(d, saved);
        body.record = d.record && trim(d.record.unit) && items.length ? { unit: trim(d.record.unit), items, source: source ? { url: source.url, label: source.label } : null } : null;
        break;
      }
      case "open_roles":
        body.open_roles = d.open_roles.map((r) => ({ title: trim(r.title), url: r.url.trim() }));
        break;
      case "links": {
        const known = new Set(saved.links.map((l) => l.url));
        body.links = d.links.map((l) => ({ url: l.url.trim(), label: known.has(l.url.trim()) ? trim(l.label) : "", detail: trim(l.detail) }));
        break;
      }
      case "facts_hidden":
        body.facts_hidden = [...d.facts_hidden].sort();
        break;
    }
  }
  return body;
}

// ------------------------------------------------------------------ what the preview shows

/** The page as it will read once saved: the draft laid over the saved content. */
/** The track record's link: the saved one while its address is unchanged, else the typed address. */
function recordSource(d: Draft, saved: Content) {
  const url = d.record?.source.trim() ?? "";
  if (!url) return null;
  const old = saved.record?.source;
  return old && old.url === url ? old : { label: url, url, detail: "" };
}

export function viewOf(d: Draft, saved: Content): { content: Content; edited: string[] } {
  const base = fromContent(saved);
  const content: Content = {
    ...saved,
    noticed: trim(d.noticed),
    // Changing what was noticed drops its citations (the server does the same).
    noticed_sources: trim(d.noticed) === trim(base.noticed) ? saved.noticed_sources : [],
    looking_for: trim(d.looking_for),
    ask: trim(d.ask),
    done: d.done.map((x) => {
      const old = x.index !== undefined ? saved.done[x.index] : undefined;
      const url = x.source.trim();
      const source = url ? (old?.source?.url === url ? old.source : { label: url, url, detail: "" }) : null;
      return {
        title: trim(x.title),
        text: trim(x.text),
        match: trim(x.match),
        metric: figure(x.metric),
        how: how(x.how),
        source,
        source_kind: source ? (/^https?:\/\/(www\.)?(github\.com|gitlab\.com|bitbucket\.org|codeberg\.org)\//i.test(source.url) ? "code" : "write_up") : "none",
      };
    }),
    figures: d.figures.map(figure).filter((f): f is Figure => f !== null),
    shared_tech: [...new Set(d.shared_tech.map(trim).filter(Boolean))],
    record: (() => {
      const items = d.record?.items.map(figure).filter((f): f is Figure => f !== null) ?? [];
      return d.record && trim(d.record.unit) && items.length ? { unit: trim(d.record.unit), items, source: recordSource(d, saved) } : null;
    })(),
    open_roles: d.open_roles.filter((r) => trim(r.title) && r.url.trim()).map((r) => ({ title: trim(r.title), url: r.url.trim() })),
    links: d.links.filter((l) => l.url.trim()).map((l) => {
      const old = saved.links.find((s) => s.url === l.url.trim());
      return { label: old ? trim(l.label) || old.label : hostOf(l.url), url: l.url.trim(), detail: trim(l.detail) };
    }),
    facts_hidden: d.facts_hidden,
  };
  const edited = [...new Set([...(saved.edited ?? []), ...changedParts(d, base)])];
  return { content, edited };
}

export function hostOf(url: string): string {
  try {
    return new URL(url.trim()).hostname.toLowerCase().replace(/^www\./, "");
  } catch {
    return url.trim();
  }
}

// ------------------------------------------------------------------ claims the profile does not back

/** The part a server field belongs to: "done[0].title" → "done". */
export const partOf = (field: string): string => field.split(/[.[]/)[0];

/** The words a warning quotes ("It says “Led a team of 12” about the sender ..."). */
export const claimOf = (text: string): string | null => text.match(/[“"]([^”"]+)[”"]/)?.[1] ?? null;

/** The text a warning's field names, in the draft (or null when that text is gone). */
export function textAt(d: Draft, field: string): string | null {
  if (field === "noticed" || field === "looking_for" || field === "ask") return d[field];
  const m = field.match(/^done\[(\d+)\]\.(title|text|match|how\.(problem|did|tradeoff))$/);
  const item = m ? d.done[Number(m[1])] : undefined;
  if (!m || !item) return null;
  return m[3] ? item.how[m[3] as keyof How] : item[m[2] as "title" | "text" | "match"];
}

/** The draft with the text at `field` replaced. */
export function withText(d: Draft, field: string, value: string): Draft {
  if (field === "noticed" || field === "looking_for" || field === "ask") return { ...d, [field]: value };
  const m = field.match(/^done\[(\d+)\]\.(title|text|match|how\.(problem|did|tradeoff))$/);
  if (!m) return d;
  const n = Number(m[1]);
  return {
    ...d,
    done: d.done.map((x, i) => (i !== n ? x : m[3] ? { ...x, how: { ...x.how, [m[3]]: value } } : { ...x, [m[2]]: value })),
  };
}

/** `text` without the sentences that hold `claim` (the server's own fix does the same per sentence). */
export function withoutClaim(text: string, claim: string): string {
  const said = claim.toLowerCase();
  const sentences = text.split(/(?<=[.!?])\s+/);
  const kept = sentences.filter((s) => !s.toLowerCase().includes(said));
  if (kept.length === sentences.length) {
    // The claim sits inside one sentence without a break: take the words out.
    const at = text.toLowerCase().indexOf(said);
    return at < 0 ? text : trim(text.slice(0, at) + text.slice(at + claim.length)).replace(/\s+([,.;!?])/g, "$1");
  }
  return kept.join(" ").trim();
}

/** A warning still applies while the draft's text holds its words. */
export const stillClaims = (d: Draft, w: Warning): boolean => {
  const claim = claimOf(w.text);
  const text = textAt(d, w.field);
  return !!claim && !!text && text.toLowerCase().includes(claim.toLowerCase());
};

// ------------------------------------------------------------------ the local copy

type Stored = { draft: Draft; version: number };
const key = (companyId: string) => `web4.proof.${companyId}`;

export function readLocal(companyId: string): Stored | null {
  try {
    const raw = localStorage.getItem(key(companyId));
    return raw ? (JSON.parse(raw) as Stored) : null;
  } catch {
    return null;
  }
}

export function writeLocal(companyId: string, value: Stored | null) {
  try {
    if (value) localStorage.setItem(key(companyId), JSON.stringify(value));
    else localStorage.removeItem(key(companyId));
  } catch {
    // private windows refuse storage: the editor still works, it just cannot keep a copy
  }
}
