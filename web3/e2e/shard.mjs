// Which spec files run in shard N of M: node e2e/shard.mjs 2 4
//
// Whole files go to one shard, the slowest first to whichever has the least work so far (as the
// Python suite's conftest.py does), so the shards finish at about the same time. A file's seconds
// come from e2e/shard-weights.json (measured in CI, summed over the file's tests; refresh it when
// the suite changes a lot). A file not listed counts as DEFAULT seconds, so a new file still lands
// in exactly one shard.
//
// E2E_SPECS (comma-separated spec file names, set by CI from scripts/affected_tests.py) limits the
// run to those files: the shards are then made from that list alone. Unset, every spec runs.
//
// Prints one Playwright filter per line, each a regular expression that matches that file only
// (`mobile.spec.ts` is not also `admin-mobile.spec.ts`). Fails, printing nothing, when the shard
// would be empty: with no filter Playwright runs every test.
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const DEFAULT = 8;

export function plan(files, weights, total) {
  const load = Array(total).fill(0);
  const shards = Array.from({ length: total }, () => []);
  const sorted = [...files].sort((a, b) => (weights[b] ?? DEFAULT) - (weights[a] ?? DEFAULT) || a.localeCompare(b));
  for (const file of sorted) {
    let lightest = 0;
    for (let i = 1; i < total; i++) if (load[i] < load[lightest]) lightest = i;
    shards[lightest].push(file);
    load[lightest] += weights[file] ?? DEFAULT;
  }
  return { shards, load };
}

const here = dirname(fileURLToPath(import.meta.url));
const everySpec = readdirSync(here).filter((name) => name.endsWith(".spec.ts"));
const chosen = (process.env.E2E_SPECS ?? "").split(",").map((name) => name.trim()).filter(Boolean);
const unknown = chosen.filter((name) => !everySpec.includes(name));
if (unknown.length > 0) {
  console.error(`E2E_SPECS names files that do not exist: ${unknown.join(", ")}`);
  process.exit(2);
}
const files = chosen.length > 0 ? everySpec.filter((name) => chosen.includes(name)) : everySpec;
const weights = JSON.parse(readFileSync(join(here, "shard-weights.json"), "utf8"));
const [index, total] = process.argv.slice(2).map(Number);
if (!Number.isInteger(index) || !Number.isInteger(total) || index < 1 || index > total) {
  console.error("usage: node e2e/shard.mjs <shard> <of>");
  process.exit(2);
}
const { shards, load } = plan(files, weights, total);
const mine = shards[index - 1];
if (mine.length === 0) {
  console.error(`shard ${index}/${total} would have no spec files (${files.length} files): Playwright would run everything`);
  process.exit(1);
}
console.error(`shard ${index}/${total}: ${mine.length} files, about ${load[index - 1].toFixed(0)} s`);
for (const file of mine) console.log(`e2e/${file.replace(/\./g, "\\.")}$`);
