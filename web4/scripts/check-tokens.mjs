// Fails when web4 steps outside the design system (docs/design.md). Two checks. Run from web4/:
// `node scripts/check-tokens.mjs`.
//
// 1. Code: a raw colour (hex, rgb(), hsl()), a Tailwind palette colour (`bg-blue-500`), Tailwind's
//    own type scale (`text-sm`) or a hand-written font size (`text-[13px]`). Use the tokens instead.
//    A deliberate exception goes in ALLOWED with the reason. (`uv run python -m scripts.theme
//    --check` looks for stray colours in the rest of the repository too: outbound/, scripts/, CSS,
//    SVG and HTML.)
// 2. Palette: the colour tokens, in light and in dark, against the rules in docs/design.md
//    "Choosing colours": AA contrast for text, and an accent that cannot be taken for a status
//    colour, with normal vision, under a warm night tint and under red-green colour blindness. The
//    tokens are written in theme/theme.toml; this reads them from src/theme.generated.css, which
//    scripts/theme.py makes from it. The two dark blocks (the system's and the switch's) must hold
//    the same values.
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

const ALLOWED = new Map();

const RULES = [
  [/#[0-9a-fA-F]{3,8}\b(?![-\w])/g, "raw hex colour"],
  [/\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch)\(\s*[\d.]+/g, "raw colour function"],
  [/\b(?:bg|text|border|ring|from|via|to|fill|stroke|outline|divide|shadow)-(?:red|blue|green|amber|emerald|rose|sky|slate|gray|zinc|indigo|violet|purple|yellow|orange|teal|cyan|pink|neutral|stone|lime|fuchsia)-\d{2,3}\b/g, "Tailwind palette colour"],
  [/\btext-(?:xs|sm|base|lg|[2-9]?xl)\b/g, "Tailwind type size"],
  [/\btext-\[\d[^\]]*\]/g, "hand-written font size"],
];

const problems = [];
const walk = (dir) => {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path);
    else if (/\.tsx?$/.test(name) && !name.endsWith("schema.ts") && !ALLOWED.has(path)) {
      readFileSync(path, "utf8").split("\n").forEach((line, i) => {
        for (const [pattern, what] of RULES) {
          for (const [hit] of line.matchAll(pattern)) {
            if (!ALLOWED.has(`${path}:${hit}`)) problems.push(`${path}:${i + 1}  ${what}: ${hit}`);
          }
        }
      });
    }
  }
};
walk("src");

// ------------------------------------------------------------------ palette

/** WCAG 2.x thresholds, never rounded: 4.499 fails. */
const AA_TEXT = 4.5;
/**
 * The accent against every status colour, as OKLab distance x 100 (about 2 is just noticeable).
 * The working rule of the colour research (docs/design.md "Choosing colours"): 14 with normal
 * vision, 10 under a 3400 K night tint, 6 under deuteranopia, protanopia, and the tint plus
 * deuteranopia (no worse than good against error, whose word always goes with it).
 */
const MIN_DELTA = { normal: 14, warm3400: 10, deutan: 6, protan: 6, "warm+deutan": 6 };
const STATUSES = ["good", "attention", "error", "working", "stopped"];

const THEME = "src/theme.generated.css";
const css = readFileSync(THEME, "utf8");
/** The declarations of the block whose selector line matches, as {name: value}. */
function block(selector) {
  const found = css.match(selector);
  if (!found) throw new Error(`${THEME} has no block ${selector}; run uv run python -m scripts.theme`);
  const open = found.index + found[0].length - 1;
  const close = css.indexOf("}", open);
  const tokens = {};
  for (const [, name, value] of css.slice(open + 1, close).matchAll(/--([\w-]+):\s*([^;]+);/g)) tokens[name] = value.trim();
  return tokens;
}

/** "#rrggbb", "#rgb" or "rgb(r g b / a)" as [r, g, b, a] in 0..1; a var() is followed. */
function parse(value, tokens, seen = new Set()) {
  const ref = value.match(/^var\(--([\w-]+)\)$/);
  if (ref) {
    if (seen.has(ref[1]) || !(ref[1] in tokens)) throw new Error(`cannot resolve ${value}`);
    seen.add(ref[1]);
    return parse(tokens[ref[1]], tokens, seen);
  }
  let m = value.match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/i);
  if (m) {
    const h = m[1].length === 3 ? [...m[1]].map((x) => x + x).join("") : m[1];
    return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255).concat(1);
  }
  m = value.match(/^rgb\(\s*(\d+)\s+(\d+)\s+(\d+)\s*(?:\/\s*([\d.]+)\s*)?\)$/);
  if (m) return [m[1], m[2], m[3]].map((x) => Number(x) / 255).concat(m[4] === undefined ? 1 : Number(m[4]));
  throw new Error(`cannot read the colour "${value}"`);
}
const over = (fg, bg) => fg.slice(0, 3).map((v, i) => fg[3] * v + (1 - fg[3]) * bg[i]).concat(1);

const lin = (v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
const enc = (v) => {
  const x = Math.min(1, Math.max(0, v));
  return x <= 0.0031308 ? x * 12.92 : 1.055 * x ** (1 / 2.4) - 0.055;
};
const luminance = ([r, g, b]) => 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
function contrast(a, b) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}
function oklab([r, g, b]) {
  const [R, G, B] = [r, g, b].map(lin);
  const l = Math.cbrt(0.4122214708 * R + 0.5363325363 * G + 0.0514459929 * B);
  const m = Math.cbrt(0.2119034982 * R + 0.6806995451 * G + 0.1073969566 * B);
  const s = Math.cbrt(0.0883024619 * R + 0.2817188376 * G + 0.6299787005 * B);
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s];
}
const deltaE = (a, b) => {
  const [p, q] = [oklab(a), oklab(b)];
  return 100 * Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);
};

// Colour blindness at full severity (Machado, Oliveira & Fernandes 2009), on linear RGB.
const MACHADO = {
  deutan: [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.01182, 0.04294, 0.968881]],
  protan: [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
};
const cvd = (c, kind) => MACHADO[kind].map((row) => enc(row.reduce((sum, k, j) => sum + k * lin(c[j]), 0)));
// A Night Shift-style warm tint: blackbody gains at 3400 K against 6500 K (Helland's fit), with no
// chromatic adaptation, so it is the worst case.
function blackbody(kelvin) {
  const t = kelvin / 100;
  const g = 99.4708025861 * Math.log(t) - 161.1195681661;
  const b = t >= 66 ? 255 : t <= 19 ? 0 : 138.5177312231 * Math.log(t - 10) - 305.0447927307;
  return [255, g, b];
}
const GAINS = blackbody(3400).map((v, i) => Math.min(1, v / blackbody(6500)[i]));
const warm = (c) => c.slice(0, 3).map((v, i) => v * GAINS[i]);
const SEEN = { normal: (c) => c, warm3400: warm, deutan: (c) => cvd(c, "deutan"), protan: (c) => cvd(c, "protan"), "warm+deutan": (c) => cvd(warm(c), "deutan") };

const light = block(/^:root \{/m);
const darkSwitch = block(/^:root\[data-theme="dark"\] \{/m);
const darkSystem = block(/^\s+:root:not\(\[data-theme="light"\]\) \{/m);
for (const name of new Set([...Object.keys(darkSwitch), ...Object.keys(darkSystem)])) {
  if (darkSwitch[name] !== darkSystem[name]) problems.push(`${THEME}: --${name} is "${darkSystem[name]}" in the system's dark block but "${darkSwitch[name]}" in [data-theme="dark"]; keep them the same (theme/theme.toml, then uv run python -m scripts.theme)`);
}

const report = [];
for (const [mode, own] of [["light", light], ["dark", darkSwitch]]) {
  const tokens = { ...light, ...own };
  const c = (name) => parse(tokens[name], tokens);
  const need = (fg, bg, why) => {
    const ratio = contrast(fg, bg);
    if (ratio < AA_TEXT) problems.push(`${mode}: ${why} is ${ratio.toFixed(2)}:1, under ${AA_TEXT}:1`);
    return ratio;
  };
  need(c("primary-ink"), c("primary"), "--primary-ink on --primary (button text)");
  need(c("primary-ink"), c("primary-hover"), "--primary-ink on --primary-hover (button text on hover)");
  for (const bg of ["bg", "surface", "surface-2"]) need(c("primary"), c(bg), `--primary as text on --${bg}`);
  for (const fg of ["ink", "ink-2", "muted"]) for (const bg of ["bg", "surface"]) need(c(fg), c(bg), `--${fg} on --${bg}`);
  // Selected and soft things (the selected nav item, a picked filter, a primary chip): their text
  // on the accent tint laid over the surface.
  const onSoft = need(c("primary-on-soft"), over(c("primary-soft"), c("surface")), "--primary-on-soft on --primary-soft over --surface");

  let closest = { d: Infinity };
  for (const status of STATUSES) {
    for (const [seen, min] of Object.entries(MIN_DELTA)) {
      const d = deltaE(SEEN[seen](c("primary")), SEEN[seen](c(status)));
      if (d < min) problems.push(`${mode}: --primary is ${d.toFixed(1)} from --${status} (${seen}); it must be at least ${min}, so the accent is never taken for a status`);
      if (d - min < closest.d - (closest.min ?? 0)) closest = { d, min, status, seen };
    }
  }
  report.push(`${mode}: button text ${contrast(c("primary-ink"), c("primary")).toFixed(2)}:1, accent text on surface ${contrast(c("primary"), c("surface")).toFixed(2)}:1, on the tint ${onSoft.toFixed(2)}:1; nearest status ${closest.status} at ${closest.d.toFixed(1)} (${closest.seen}, needs ${closest.min})`);
}

if (problems.length) {
  console.error(`Off the design system (see docs/design.md):\n  ${problems.join("\n  ")}`);
  process.exit(1);
}
console.log(`Design tokens: every colour and font size comes from the system, and the palette passes.\n  ${report.join("\n  ")}`);
