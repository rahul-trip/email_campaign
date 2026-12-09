import assert from "node:assert/strict";
import { test } from "node:test";
import { refusedFields, withDerived, withoutLevel } from "./derive.ts";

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
});

test("the field is the latest title without level or employer, else a saved role or search title", () => {
  assert.equal(withDerived({ signature_title: "Senior Payroll Manager at Acme" }, null).industry, "Payroll Manager");
  assert.equal(withDerived({ signature_title: "Head of" }, "Roles I want: Pay Analyst.").industry, "Pay Analyst");
  assert.equal(withDerived({}, null, ["Senior Reward Partner"]).industry, "Reward Partner");
  assert.equal(withDerived({ industry: "Pay" }, null, ["X"]).industry, "Pay");
});
