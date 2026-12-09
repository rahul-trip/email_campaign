import assert from "node:assert/strict";
import { test } from "node:test";
import { avoidGroups, groupRelation, proposalKept, setGroup, sitesText } from "./proposals.ts";

const wm = (domain: string, avoid = false) => ({ name: "Walmart", domain, relation: "current" as const, avoid });

test("rows that share a name form one group, in first-seen order", () => {
  const v = [wm("walmart.com"), { name: "Acme", domain: "", relation: "current" as const, avoid: false }, wm("samsclub.com")];
  assert.deepEqual(avoidGroups(v), [{ name: "Walmart", idx: [0, 2] }, { name: "Acme", idx: [1] }]);
  assert.equal(sitesText(5), "5 sites");
  assert.equal(sitesText(1), "1 site");
});

test("a group change sets every site and keeps each domain; others are untouched", () => {
  const v = [wm("walmart.com"), { name: "Acme", domain: "", relation: "current" as const, avoid: false }, wm("samsclub.com", true)];
  const out = setGroup(v, [0, 2], { avoid: true, relation: "former" });
  assert.deepEqual(out.map((r) => [r.domain, r.avoid, r.relation]), [["walmart.com", true, "former"], ["", false, "current"], ["samsclub.com", true, "former"]]);
  assert.equal(groupRelation(v, [0, 2]), "current");
  assert.equal(groupRelation(out.map((r, i) => (i === 0 ? { ...r, relation: "current" as const } : r)), [0, 2]), null);
});

const acme = { name: "Acme", domain: "", relation: "current" as const, avoid: false };

test("answering a proposal keeps the picked relation, unticked", () => {
  assert.deepEqual(proposalKept([], acme, "former"), [{ ...acme, relation: "former", avoid: false }]);
});

test("a saved row with the same name wins over a proposal", () => {
  const saved = [{ name: "Acme", domain: "acme.example", relation: "former" as const, avoid: true }];
  assert.deepEqual(proposalKept(saved, acme, "current", true), saved);
});
