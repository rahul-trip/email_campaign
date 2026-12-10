import assert from "node:assert/strict";
import { test } from "node:test";
import { choose, keep, readKept } from "./listState.ts";

const store = () => {
  const m = new Map<string, string>();
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) };
};

test("the link wins, then what the device remembers, then the fallback", () => {
  const allowed = ["fit", "oldest", "newest"] as const;
  assert.equal(choose("oldest", "newest", allowed, "fit"), "oldest");
  assert.equal(choose(undefined, "newest", allowed, "fit"), "newest");
  assert.equal(choose("bogus", "also-bogus", allowed, "fit"), "fit");
});

test("a choice is kept per page and forgotten on request", () => {
  const s = store();
  keep("review", "sort", "oldest", s);
  keep("records", "sort", "name", s);
  assert.deepEqual(readKept("review", s), { sort: "oldest" });
  keep("review", "sort", undefined, s);
  assert.deepEqual(readKept("review", s), {});
  assert.deepEqual(readKept("records", s), { sort: "name" });
});

test("broken or refused storage is an empty memory, never an error", () => {
  assert.deepEqual(readKept("x", { getItem: () => "not json" }), {});
  assert.deepEqual(readKept("x", { getItem: () => "[1]" }), {});
  assert.deepEqual(readKept("x", { getItem: () => { throw new Error("denied"); } }), {});
  assert.doesNotThrow(() => keep("x", "k", "v", { getItem: () => null, setItem: () => { throw new Error("full"); } }));
});
