// Fails when web3 code steps outside the design system (docs/design.md): a raw hex colour, a
// Tailwind palette colour (`bg-blue-500`), Tailwind's own type scale (`text-sm`) or a hand-written
// font size (`text-[13px]`). Use the tokens in src/styles.css instead. Run from web3/:
// `node scripts/check-tokens.mjs`. A deliberate exception goes in ALLOWED with the reason.
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

const ALLOWED = new Map([
  ["src/ui/Logo.tsx", "the mark's fixed colours for the favicon-sized version"],
  ["src/pages/Onboarding.tsx:#c7d2fe", "the orb's highlight; an SVG gradient stop needs a solid colour"],
]);

const RULES = [
  [/#[0-9a-fA-F]{3,8}\b(?![-\w])/g, "raw hex colour"],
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

if (problems.length) {
  console.error(`Off the design system (see docs/design.md):\n  ${problems.join("\n  ")}`);
  process.exit(1);
}
console.log("Design tokens: every colour and font size comes from the system.");
