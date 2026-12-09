import assert from "node:assert/strict";
import { test } from "node:test";
import { droppedNote, oneItem, splitList } from "./lists.ts";

const items = (t: string, ex: string[] = [], l = {}) => splitList(t, ex, l).items;

test("commas, semicolons, lines", () => {
  assert.deepEqual(items("a, b; c\nd"), ["a", "b", "c", "d"]);
  assert.deepEqual(items("a,b,"), ["a", "b"]);
});
test("bullets and numbering", () => {
  assert.deepEqual(items("• One\n- Two\n* Three\n– Four"), ["One", "Two", "Three", "Four"]);
  assert.deepEqual(items("1. A\n2) B\n(3) C"), ["A", "B", "C"]);
});
test("single item stays whole; hyphenated and negative words are kept", () => {
  assert.deepEqual(items("Finance lead"), ["Finance lead"]);
  assert.deepEqual(items("full-stack\n-5 degrees"), ["full-stack", "-5 degrees"]);
  assert.deepEqual(items("and so on"), ["and so on"]);
});
test("commas inside brackets stay", () => {
  assert.deepEqual(items("Ops (EMEA, APAC), Sales"), ["Ops (EMEA, APAC)", "Sales"]);
});
test("duplicates ignored case-insensitively, also against existing", () => {
  const r = splitList("a, A, b, C", ["c"]);
  assert.deepEqual(r.items, ["a", "b"]);
  assert.equal(r.dropped.duplicate, 2);
});
test("limits", () => {
  const r = splitList("a, b, c, toolongitem", ["x"], { max: 3, maxLen: 5 });
  assert.deepEqual(r.items, ["a", "b"]);
  assert.equal(r.dropped.tooMany, 1);
  assert.equal(r.dropped.tooLong, 1);
  assert.match(droppedNote(r.dropped, { max: 3, maxLen: 5 }), /at most 3/);
});
test("invisible spaces and empties", () => {
  assert.deepEqual(items("a​,  b ,, ;\n\n"), ["a", "b"]);
  assert.equal(oneItem("  Finance,  Ops "), "Finance, Ops");
});
