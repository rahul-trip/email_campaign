/**
 * Lists a person pastes: one item per comma, semicolon or line, with bullets and numbering
 * dropped. Pure: no React, so the chip boxes and the chat-assistant answer share it.
 * A comma inside brackets stays ("Operations (EMEA, APAC)").
 */

export type ListLimits = { max?: number; maxLen?: number };
export type SplitResult = { items: string[]; dropped: { duplicate: number; tooMany: number; tooLong: number } };

const BULLET = /^\s*(?:[•·▪◦●‣*–—-]\s+|[•·▪◦●‣])/;
const NUMBER = /^\s*(?:\(\d{1,3}\)|\d{1,3}[.)])\s+/;
const INVISIBLE = /[​-‍⁠﻿]/g;

/** Text cut into raw pieces, before trimming and limits. */
export function pieces(text: string): string[] {
  const out: string[] = [];
  for (const raw of text.replace(INVISIBLE, "").replace(/ /g, " ").split(/\r\n|\r|\n/)) {
    let line = raw.replace(NUMBER, "").replace(BULLET, "");
    let depth = 0;
    let start = 0;
    for (let i = 0; i < line.length; i++) {
      const c = line[i];
      if (c === "(" || c === "[") depth++;
      else if ((c === ")" || c === "]") && depth > 0) depth--;
      else if ((c === "," || c === ";" || c === "，" || c === "；") && depth === 0) {
        out.push(line.slice(start, i));
        start = i + 1;
      }
    }
    line = line.slice(start);
    out.push(line);
  }
  return out.map((p) => p.replace(/\s+/g, " ").trim()).filter(Boolean);
}

/** Candidates checked against the limits and what is already there. */
export function admit(candidates: string[], existing: string[] = [], limits: ListLimits = {}): SplitResult {
  const seen = new Set(existing.map((v) => v.toLowerCase()));
  const items: string[] = [];
  const dropped = { duplicate: 0, tooMany: 0, tooLong: 0 };
  for (const item of candidates) {
    if (limits.maxLen && item.length > limits.maxLen) dropped.tooLong++;
    else if (seen.has(item.toLowerCase())) dropped.duplicate++;
    else if (limits.max !== undefined && existing.length + items.length >= limits.max) dropped.tooMany++;
    else {
      seen.add(item.toLowerCase());
      items.push(item);
    }
  }
  return { items, dropped };
}

/** New items to add to `existing`, respecting the field's count and length limits. */
export const splitList = (text: string, existing: string[] = [], limits: ListLimits = {}): SplitResult => admit(pieces(text), existing, limits);

/** What one typed item is: as typed, trimmed, commas kept (a role like "Finance, Operations lead"). */
export const oneItem = (text: string) => text.replace(INVISIBLE, "").replace(/\s+/g, " ").trim();

/** One plain sentence about what was left out, or "" when nothing was. */
export function droppedNote(d: SplitResult["dropped"], limits: ListLimits = {}): string {
  const parts: string[] = [];
  if (d.tooMany) parts.push(`${d.tooMany} not added: the list holds at most ${limits.max}`);
  if (d.tooLong) parts.push(`${d.tooLong} not added: longer than ${limits.maxLen} characters`);
  if (d.duplicate) parts.push(`${d.duplicate} already in the list`);
  return parts.length ? `${parts.join("; ")}.` : "";
}
