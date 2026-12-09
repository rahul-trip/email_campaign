/**
 * A tolerant reader for what a chat assistant pastes: text around the JSON, code fences, smart or
 * single quotes, trailing commas, bare keys, comments, HTML entities, zero-width spaces. It only
 * reads: nothing here evaluates code. Errors are plain sentences with a line number.
 */

const NAMED: { [name: string]: string } = { amp: "&", quot: '"', apos: "'", lt: "<", gt: ">", nbsp: " ", ldquo: "“", rdquo: "”", lsquo: "‘", rsquo: "’", ndash: "–", mdash: "—", hellip: "…" };

/** `&amp;`, `&#32;`, `&#x20;` and the like, decoded (once). */
export function decodeEntities(text: string): string {
  return text.replace(/&(?:#(\d{1,7})|#[xX]([0-9a-fA-F]{1,6})|([a-zA-Z]{2,8}));/g, (all, dec: string | undefined, hex: string | undefined, name: string | undefined) => {
    if (name) return NAMED[name.toLowerCase()] ?? all;
    const code = dec ? Number(dec) : parseInt(hex as string, 16);
    return code > 0 && code <= 0x10ffff ? String.fromCodePoint(code) : all;
  });
}

export class ReadError extends Error {}

const OPEN_QUOTES: { [q: string]: string[] } = { '"': ['"', "”", "“"], "'": ["'", "’", "‘"], "“": ['"', "”", "“"], "”": ['"', "”", "“"], "‘": ["'", "’", "‘"], "’": ["'", "’", "‘"] };

class Reader {
  i = 0;
  readonly s: string;
  constructor(s: string) {
    this.s = s;
  }
  line(at = this.i) {
    return this.s.slice(0, at).split("\n").length;
  }
  fail(what: string, at = this.i): never {
    throw new ReadError(`line ${this.line(at)}: ${what}`);
  }
  space() {
    for (;;) {
      const c = this.s[this.i];
      if (c !== undefined && /\s/.test(c)) this.i++;
      else if (c === "/" && this.s[this.i + 1] === "/") this.skipTo("\n");
      else if (c === "#") this.skipTo("\n");
      else if (c === "/" && this.s[this.i + 1] === "*") {
        const end = this.s.indexOf("*/", this.i + 2);
        this.i = end < 0 ? this.s.length : end + 2;
      } else return;
    }
  }
  skipTo(ch: string) {
    const end = this.s.indexOf(ch, this.i);
    this.i = end < 0 ? this.s.length : end;
  }
  value(): unknown {
    this.space();
    const c = this.s[this.i];
    if (c === undefined) this.fail("a value is cut off");
    if (c === "{") return this.object();
    if (c === "[") return this.array();
    if (c in OPEN_QUOTES) return this.string();
    return this.bare();
  }
  string(): string {
    const open = this.s[this.i];
    const closers = OPEN_QUOTES[open];
    const start = this.i;
    this.i++;
    let out = "";
    while (this.i < this.s.length) {
      const c = this.s[this.i];
      if (c === "\\") {
        const n = this.s[this.i + 1];
        const map: { [k: string]: string } = { n: "\n", t: "\t", r: "\r", b: "\b", f: "\f" };
        if (n === "u" && /^[0-9a-fA-F]{4}$/.test(this.s.slice(this.i + 2, this.i + 6))) {
          out += String.fromCharCode(parseInt(this.s.slice(this.i + 2, this.i + 6), 16));
          this.i += 6;
        } else {
          out += n === undefined ? "" : (map[n] ?? n);
          this.i += 2;
        }
        continue;
      }
      // A closing quote only counts when what follows could end a value; otherwise it is text.
      if (closers.includes(c)) {
        const after = this.s.slice(this.i + 1).match(/^\s*(?:(\/\/[^\n]*|\/\*[\s\S]*?\*\/)\s*)*(.?)/);
        const next = after ? after[2] : "";
        if (next === "" || ",:}]".includes(next)) {
          this.i++;
          return out;
        }
      }
      out += c;
      this.i++;
    }
    return this.fail("a value is cut off", start);
  }
  bare(): unknown {
    const m = /^[^,\n}\]]*/.exec(this.s.slice(this.i));
    const raw = (m?.[0] ?? "").replace(/\s*(\/\/.*|#.*)$/, "").trim();
    if (!raw) this.fail("a value is missing");
    this.i += m?.[0].length ?? 0;
    if (raw === "true") return true;
    if (raw === "false") return false;
    if (raw === "null" || raw === "None") return null;
    if (/^-?\d+(\.\d+)?$/.test(raw)) return Number(raw);
    return raw;
  }
  array(): unknown[] {
    const start = this.i;
    this.i++;
    const out: unknown[] = [];
    for (;;) {
      this.space();
      const c = this.s[this.i];
      if (c === undefined) this.fail("a list is cut off (no closing ])", start);
      if (c === "]") {
        this.i++;
        return out;
      }
      if (c === ",") {
        this.i++;
        continue;
      }
      out.push(this.value());
    }
  }
  key(): string {
    const c = this.s[this.i];
    if (c in OPEN_QUOTES) return this.string();
    const m = /^[A-Za-z_][\w .-]*?(?=\s*[:=])/.exec(this.s.slice(this.i));
    if (!m) return this.fail("a field name is missing or has no colon after it");
    this.i += m[0].length;
    return m[0];
  }
  object(): { [k: string]: unknown } {
    const start = this.i;
    this.i++;
    const out: { [k: string]: unknown } = {};
    for (;;) {
      this.space();
      const c = this.s[this.i];
      if (c === undefined) this.fail("the answer is cut off (no closing })", start);
      if (c === "}") {
        this.i++;
        return out;
      }
      if (c === ",") {
        this.i++;
        continue;
      }
      const key = this.key();
      this.space();
      if (this.s[this.i] !== ":" && this.s[this.i] !== "=") this.fail(`“${key}” has no value (a colon is missing)`);
      this.i++;
      out[key] = this.value();
    }
  }
}

/** Clean the text: entities, invisible and non-breaking spaces. */
export const clean = (text: string) => decodeEntities(text).replace(/[​-‍⁠﻿]/g, "").replace(/[   ]/g, " ").replace(/\r\n?/g, "\n");

/** The first JSON-like object or array in the text, read tolerantly. Throws a ReadError in plain words. */
export function readLoose(text: string): unknown {
  const s = clean(text);
  const starts = [...s.matchAll(/[{[]/g)].map((m) => m.index as number);
  if (!starts.length) throw new ReadError("There is no JSON in this answer (nothing starting with { ).");
  let first: ReadError | null = null;
  for (const at of starts) {
    const r = new Reader(s);
    r.i = at;
    try {
      const v = r.value();
      if (typeof v === "object" && v !== null && (Array.isArray(v) || Object.keys(v).length)) return v;
    } catch (e) {
      if (!(e instanceof ReadError)) throw e;
      first ??= e;
    }
  }
  throw first ?? new ReadError("The JSON in this answer is empty.");
}
