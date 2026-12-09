import assert from "node:assert/strict";
import { test } from "node:test";
import { proposalKept } from "./proposals.ts";

const acme = { name: "Acme", domain: "", relation: "current" as const, avoid: false };

test("answering a proposal keeps the picked relation, unticked", () => {
  assert.deepEqual(proposalKept([], acme, "former"), [{ ...acme, relation: "former", avoid: false }]);
});

test("a saved row with the same name wins over a proposal", () => {
  const saved = [{ name: "Acme", domain: "acme.example", relation: "former" as const, avoid: true }];
  assert.deepEqual(proposalKept(saved, acme, "current", true), saved);
});
