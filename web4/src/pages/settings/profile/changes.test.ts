import assert from "node:assert/strict";
import { test } from "node:test";
import { parseAnswer, promptFor, readAnswer, readNote } from "./changes.ts";
import { decodeEntities } from "./lenient.ts";

const T = { signature_title: "", years: 0, technologies: [] as string[], greeting: "Hi", narrative: "", avoid_companies: [] as unknown[], reviewed_at: null };
const ok = (s: string) => readAnswer(s, T).profile;

test("plain JSON", () => assert.deepEqual(ok('{"years": 6, "technologies": ["Go"]}'), { years: 6, technologies: ["Go"] }));
test("text around, fences", () => {
  assert.deepEqual(ok('Sure! Here you go:\n```json\n{"years": 3}\n```\nHope it helps {really}.'), { years: 3 });
});
test("smart quotes", () => assert.deepEqual(ok("{“signature_title”: “Backend engineer”}"), { signature_title: "Backend engineer" }));
test("single quotes, bare keys, trailing commas, comments", () => {
  assert.deepEqual(ok("{ // hi\n years: 4, /* x */ technologies: ['Go', 'Rust',], }"), { years: 4, technologies: ["Go", "Rust"] });
});
test("entities and numeric references everywhere", () => {
  assert.deepEqual(ok("{&quot;signature_title&quot;:&quot;R&amp;D&#32;lead&#x21;&quot;}"), { signature_title: "R&D lead!" });
  assert.match(decodeEntities("x&#x20;&#32;&nbsp;y"), /^x\s{3}y$/);
});
test("zero-width and non-breaking spaces", () => {
  assert.deepEqual(ok('{​"years": 7}'), { years: 7 });
});
test("wrapped in another object or array", () => {
  assert.deepEqual(ok('{"profile": {"years": 2}}'), { years: 2 });
  assert.deepEqual(ok('[{"years": 2}]'), { years: 2 });
  assert.throws(() => readAnswer('[{"years": 2},{"years": 3}]', T), /list/);
});
test("stringified years, list as string", () => {
  assert.deepEqual(ok('{"years": "5 years", "technologies": "1. Go\\n2) Rust, Zig"}'), { years: 5, technologies: ["Go", "Rust", "Zig"] });
});
test("per-key errors do not fail the rest; unknown keys listed", () => {
  const r = readAnswer('{"years": "lots", "technologies": ["Go"], "mood": "happy", "greeting": "Yo"}', T);
  assert.deepEqual(r.profile, { technologies: ["Go"] });
  assert.deepEqual(r.unknown, ["mood"]);
  assert.deepEqual(r.errors.map((e) => e.key), ["years", "greeting"]);
  assert.match(readNote(r), /mood/);
});
test("greeting is matched loosely", () => assert.deepEqual(ok('{"greeting": "hello,"}'), { greeting: "Hello" }));
test("html is stripped", () => assert.deepEqual(ok('{"narrative": "<p>I <b>build</b> things</p>"}'), { narrative: "I build things" }));
test("avoid_companies from strings", () => assert.deepEqual(ok('{"avoid_companies": ["Acme"]}'), { avoid_companies: [{ name: "Acme", avoid: true }] }));
test("null and reviewed_at skipped", () => assert.deepEqual(ok('{"years": null, "reviewed_at": "x"}'), {}));
test("cut-off answers say where", () => {
  assert.throws(() => readAnswer('{\n"years": 3,\n"narrative": "abc', T), /line 3: a value is cut off/);
  assert.throws(() => readAnswer('{"years": 3', T), /line 1: the answer is cut off/);
  assert.throws(() => readAnswer("no json here", T), /no JSON/);
  assert.throws(() => readAnswer("   ", T), /Paste/);
});
test("no raw parser errors leak", () => {
  for (const bad of ["{", "{{{", '{"a"', "{:}", "[1,2"]) {
    try {
      readAnswer(bad, T);
    } catch (e) {
      assert.doesNotMatch((e as Error).message, /JSON\.parse|Unexpected token|position \d/);
    }
  }
});
test("parseAnswer throws only when nothing is usable", () => {
  assert.deepEqual(parseAnswer('{"years": 1, "x": 2}', T), { years: 1 });
  assert.throws(() => parseAnswer('{"x": 2}', T), /not profile fields: x/);
  assert.throws(() => parseAnswer('{"years": "many"}', T), /whole number/);
});
test("quote inside a value is kept", () => assert.deepEqual(ok('{"narrative": "He said "hi" to me"}'), { narrative: 'He said "hi" to me' }));
test("prompt names keys, types, the example and the current values", () => {
  const p = promptFor(T, ["https://x.example"]);
  assert.match(p, /ONLY one JSON object/);
  assert.match(p, /technologies: list of strings/);
  assert.match(p, /years: whole number 0-60/);
  assert.match(p, /"years": 0/);
  assert.match(p, /https:\/\/x.example/);
  assert.doesNotMatch(p, /reviewed_at: /);
});
