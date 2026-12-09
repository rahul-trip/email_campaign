import assert from "node:assert/strict";
import { test } from "node:test";
import { HINTS, MAX_HINT_WORDS, hintWords, isOneSentence } from "./hints.ts";

test("every hint is one short sentence", () => {
  for (const [key, text] of Object.entries(HINTS)) {
    assert.ok(hintWords(text) <= MAX_HINT_WORDS, `${key} has ${hintWords(text)} words`);
    assert.ok(isOneSentence(text), `${key} is more than one sentence`);
  }
});
