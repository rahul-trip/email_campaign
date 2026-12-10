import assert from "node:assert/strict";
import { test } from "node:test";
import { completeness, facts, firstName, greeting, haveKinds, mostValuableMissing, nextStep, rolesFromSearch, rolesOfSearch, sourcesNote, type NextInput } from "./nextStep.ts";

const base: NextInput = { setupDone: true, review: 0, linkedin: 0, missing: null, searching: true, looked: 5, nouns: { message: "intro note", messages: "intro notes" } };

test("greeting follows the hour", () => {
  assert.equal(greeting(6), "Good morning");
  assert.equal(greeting(12), "Good afternoon");
  assert.equal(greeting(18), "Good evening");
});

test("first name never falls back to an email", () => {
  assert.equal(firstName("Sam Sample", ""), "Sam");
  assert.equal(firstName("", "Pat Example"), "Pat");
  assert.equal(firstName("sam@example.com", ""), "");
});

test("rules apply in order", () => {
  assert.equal(nextStep({ ...base, setupDone: false, review: 3 }).key, "setup");
  assert.equal(nextStep({ ...base, review: 3, linkedin: 2 }).primary?.label, "Review 3 intro notes");
  assert.equal(nextStep({ ...base, review: 1 }).primary?.label, "Review 1 intro note");
  assert.equal(nextStep({ ...base, linkedin: 2, missing: { label: "x", target: { to: "/settings" } } }).key, "linkedin");
  assert.equal(nextStep({ ...base, missing: { label: "your résumé", target: { to: "/settings" } } }).primary?.label, "Add your résumé");
  assert.equal(nextStep({ ...base, searching: false, looked: 0 }).key, "search");
});

test("caught up has no primary button", () => {
  const s = nextStep(base);
  assert.equal(s.key, "caught_up");
  assert.equal(s.primary, undefined);
  assert.ok(s.secondary);
});

test("completeness counts filled facts honestly", () => {
  const fs = facts("job", { signature_title: "Analyst", years: 7, location: "Pune", roles_sought: ["A"] }, { salary: "INR 25,00,000", segments: [] });
  assert.deepEqual(completeness(fs), { filled: 5, total: 7, complete: false });
  assert.equal(fs.find((f) => f.key === "salary")?.value, "INR 25,00,000");
  const c = facts("customer", { company_name: "Acme", mission: "Tools", target_verticals: ["Retail"], signature_name: "A", signature_title: "B", domain: "acme.test" }, { salary: "", segments: [] });
  assert.equal(completeness(c).complete, true);
  assert.equal(facts("customer", {}, { salary: "", segments: ["SaaS"] }).find((f) => f.key === "to")?.value, "SaaS");
});

test("most valuable missing asks for sources first, for job seekers", () => {
  const fs = facts("job", {}, { salary: "", segments: [] });
  assert.equal(mostValuableMissing("job", fs, haveKinds([]))?.label, "your résumé");
  assert.equal(mostValuableMissing("job", fs, haveKinds(["resume"]))?.label, "your LinkedIn profile");
  assert.equal(mostValuableMissing("job", fs, haveKinds(["resume", "linkedin", "github"]))?.label, "current role");
  assert.equal(mostValuableMissing("customer", facts("customer", {}, { salary: "", segments: [] }), null)?.label, "company");
});

test("roles come from the saved search when the profile lacks them", () => {
  const search = "Companies that could hire me.\nRoles I want: Product Manager, Programme Manager.\nWhere: Pune.";
  const fs = facts("job", {}, { salary: "", segments: [], roles: rolesFromSearch(search) });
  assert.equal(fs.find((f) => f.key === "roles")?.value, "Product Manager, Programme Manager");
});

test("an unset salary floor is optional, never a problem", () => {
  const fs = facts("job", {}, { salary: "", segments: [] });
  const salary = fs.find((f) => f.key === "salary")!;
  assert.equal(salary.optional, true);
  assert.equal(mostValuableMissing("job", [salary], null), null);
  assert.equal(completeness(fs).total, fs.length - 1);
});

test("sources are named in words", () => {
  const none = { resume: false, linkedin: false, github: false, website: false };
  assert.match(sourcesNote({ ...none, linkedin: true }), /Add your résumé, or one more/);
  assert.match(sourcesNote({ ...none, resume: true }), /Read: résumé\. A résumé alone is enough/);
  assert.match(sourcesNote(none), /Nothing read yet/);
});

test("a corporate profile with roles only as the search's titles, and no salary floor, has nothing missing", () => {
  const roles = rolesOfSearch("Companies that hire.", ["Total Rewards Manager", " "]);
  const fs = facts("job", { signature_title: "Analyst", years: 7, location: "Pune", timezone: "Asia/Kolkata", notice_period: "30 days" }, { salary: "", segments: [], roles });
  assert.deepEqual(roles, ["Total Rewards Manager"]);
  assert.equal(fs.filter((f) => f.missing && !f.optional).length, 0);
});

test("a seller is asked for the brief, then a first search, then a mailbox", () => {
  const seller = { briefMissing: false, targets: 0, mailbox: "ok" as const };
  assert.equal(nextStep({ ...base, seller: { ...seller, briefMissing: true } }).key, "brief");
  assert.equal(nextStep({ ...base, searching: false, looked: 0, seller }).primary?.label, "Run your first search");
  assert.equal(nextStep({ ...base, seller: { ...seller, mailbox: "none" } }).key, "mailbox");
  assert.equal(nextStep({ ...base, seller: { ...seller, mailbox: "broken" } }).primary?.label, "Reconnect mailbox");
  assert.equal(nextStep({ ...base, review: 2, seller: { ...seller, briefMissing: true } }).key, "review");
});
