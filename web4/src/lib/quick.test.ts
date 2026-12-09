import assert from "node:assert/strict";
import { test } from "node:test";
import { quickAnswers } from "./quick.ts";

const source = { sections: [{ fields: [{ key: "years", quick_answers: [{ value: 3, label: "3 years" }] }, { key: "kind", quick_answers: null }, { key: "avoid", quick_answers: [{ value: "Gambling" }] }] }] };

test("quick answers are read by field key as text", () => {
  assert.deepEqual(quickAnswers(source, "years"), [{ value: "3", label: "3 years" }]);
  assert.deepEqual(quickAnswers(source, "avoid"), [{ value: "Gambling", label: "Gambling" }]);
});

test("a field with none, an unknown field or no draft gives nothing", () => {
  assert.deepEqual(quickAnswers(source, "kind"), []);
  assert.deepEqual(quickAnswers(source, "nope"), []);
  assert.deepEqual(quickAnswers(null, "years"), []);
});
