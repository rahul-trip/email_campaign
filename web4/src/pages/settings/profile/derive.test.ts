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
