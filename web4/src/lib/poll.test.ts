import assert from "node:assert/strict";
import { test } from "node:test";
import { POLL_MS, poll, pollWhile } from "./poll.ts";

test("one map: counts 20s, lists 30s, a running search 5s", () => {
  assert.deepEqual(POLL_MS, { counts: 20_000, lists: 30_000, live: 5_000 });
  assert.equal(poll.counts.refetchInterval, 20_000);
  assert.equal(poll.lists.refetchInterval, 30_000);
  assert.equal(poll.live.refetchInterval, 5_000);
});

test("every kind pauses when the tab is hidden and asks again when it returns", () => {
  for (const kind of [poll.counts, poll.lists, poll.live, pollWhile(() => true)]) {
    assert.equal(kind.refetchIntervalInBackground, false);
    assert.equal(kind.refetchOnWindowFocus, true);
  }
});

test("pollWhile is quick only while something is in flight", () => {
  const busy = pollWhile<string[]>((d) => Boolean(d?.includes("running")));
  assert.equal(busy.refetchInterval({ state: { data: ["running"] } }), 5_000);
  assert.equal(busy.refetchInterval({ state: { data: ["done"] } }), 30_000);
  assert.equal(busy.refetchInterval({ state: { data: undefined } }), 30_000);
  const once = pollWhile<string>((d) => d === "running", false);
  assert.equal(once.refetchInterval({ state: { data: "done" } }), false);
  assert.equal(once.refetchInterval({ state: { data: "running" } }), 5_000);
});
