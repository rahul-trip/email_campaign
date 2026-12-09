import assert from "node:assert/strict";
import { test } from "node:test";
import { aboutFromRoles, refusedFields, refusedKeys, withDerived, withoutLevel } from "./derive.ts";

test("roles come from the saved search, field and wish are derived without level words", () => {
  const got = withDerived({ signature_title: "Senior Total Rewards Manager" }, "Roles I want: Senior HRIS Manager, Total Rewards Manager.");
  assert.deepEqual(got.roles_sought, ["Senior HRIS Manager", "Total Rewards Manager"]);
  assert.equal(got.industry, "Total Rewards Manager");
  assert.equal(got.mission, "I want HRIS Manager, Total Rewards Manager work.");
});

test("saved values are kept", () => {
  const got = withDerived({ roles_sought: ["A"], industry: "Pay", mission: "Mine" }, "Roles I want: B.");
  assert.deepEqual(got, { roles_sought: ["A"], industry: "Pay", mission: "Mine" });
  assert.equal(withoutLevel("Lead Analyst"), "Analyst");
});

test("a refused save names the field in plain words", () => {
  assert.match(refusedFields([{ field: "years", message: "x" }, { field: "roles_sought.3", message: "y" }]) ?? "", /Roles you want/);
  assert.equal(refusedFields([{ field: "signature_title", message: "String should have at most 200 characters" }]), "Headline is too long (max 200 characters).");
  assert.equal(refusedFields([{ field: "roles_sought", message: "List should have at most 10 items after validation, not 11" }]), "Roles you want has too many items (max 10).");
  assert.deepEqual(refusedKeys([{ field: "signature_title" }, { field: "nope" }]), ["signature_title"]);
});

test("About text with a level or stale roles gets a rewrite from the confirmed roles", () => {
  const about = "I run people programs. Looks for mid-level work in Operations Management, Process Management or Training & Development. Based in Pune.";
  const got = aboutFromRoles(about, ["Senior Total Rewards Manager"]);
  assert.equal(got?.text, "I run people programs. Looks for Total Rewards Manager work. Based in Pune.");
  assert.equal(aboutFromRoles("Looks for Total Rewards work.", ["Total Rewards Manager"]), null);
  assert.equal(aboutFromRoles(about, []), null);
});

test("the field is the latest title without level or employer, else a saved role or search title", () => {
  assert.equal(withDerived({ signature_title: "Senior Payroll Manager at Acme" }, null).industry, "Payroll Manager");
  assert.equal(withDerived({ signature_title: "Head of" }, "Roles I want: Pay Analyst.").industry, "Pay Analyst");
  assert.equal(withDerived({}, null, ["Senior Reward Partner"]).industry, "Reward Partner");
  assert.equal(withDerived({ industry: "Pay" }, null, ["X"]).industry, "Pay");
});

test("The About suggestion never names an employer or a private term", () => {
  const about = "I ran payroll at Examplecorp for six years. Looks for mid-level work in Operations Management. Based in Pune. Gridco Atlas helped.";
  const got = aboutFromRoles(about, ["Total Rewards Manager"], ["Examplecorp", "Gridco Atlas"]);
  assert.equal(got?.text, "Looks for Total Rewards Manager work. Based in Pune.");
  assert.doesNotMatch(got?.text ?? "", /Examplecorp|Gridco/);
});
