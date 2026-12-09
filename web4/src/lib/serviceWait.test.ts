import assert from "node:assert/strict";
import { test } from "node:test";
import { serviceWaitNote } from "./serviceWait.ts";

test("a usage limit is said in plain words, with no vendor", () => {
  const note = serviceWaitNote(["We could not search the web just now: a usage limit was reached. We'll try again."]);
  assert.match(note?.title ?? "", /waiting on a service limit/);
  assert.doesNotMatch(JSON.stringify(note), /tavily/i);
});
test("nothing held says nothing", () => {
  assert.equal(serviceWaitNote([null, "A step stopped"]), null);
  assert.equal(serviceWaitNote(undefined), null);
});
