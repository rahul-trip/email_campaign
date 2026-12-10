import assert from "node:assert/strict";
import { test } from "node:test";
import type { Away } from "./api.ts";
import { letter, plain } from "./words.ts";

const away = (change: Partial<Away> = {}): Away => ({ since: "2026-12-10T00:00:00Z", read: 12, worth_your_time: 14, written: 6, held: [], paused: false, ...change });

test("the desk letter states the counts and nothing else", () => {
  assert.equal(plain(letter(away())), "Since you were last here I read 12 companies, found 14 worth your time and wrote 6 notes.");
});

test("the desk letter says why notes were held, and counts them together", () => {
  const text = plain(letter(away({ held: [{ reason: "pay band was missing", count: 1 }, { reason: "no named contact", count: 1 }] })));
  assert.ok(text.includes("2 I held back: pay band was missing; no named contact."));
});

test("the desk letter is singular for one", () => {
  assert.ok(plain(letter(away({ read: 1, written: 1 }))).includes("read 1 company"));
});

test("the desk letter is honest about a quiet stretch and about a pause", () => {
  const none = { read: 0, worth_your_time: 0, written: 0 };
  assert.match(plain(letter(away(none))), /^Nothing new/);
  assert.match(plain(letter(away({ ...none, paused: true }))), /^I am paused/);
});
