import assert from "node:assert/strict";
import { test } from "node:test";
import { suggest, usedBy, warnings, type AdvModel, type Choices } from "./modelAdvice.ts";

const m = (code: string, o: Partial<AdvModel> = {}): AdvModel => ({ code, label: code, max_tokens: 4000, reasoning_effort: "", input_credits: 10, output_credits: 10, ...o });
const none: Choices = { default: "", writer: "", extract: "", draft: "", screening: "", planning: "", brief: "" };

test("the cheapest low-effort model with enough tokens is suggested, never the default", () => {
  const models = [m("big", { input_credits: 1, output_credits: 1 }), m("a", { input_credits: 5, output_credits: 5 }), m("b", { input_credits: 2, output_credits: 2, reasoning_effort: "high" }), m("c", { input_credits: 3, output_credits: 3, reasoning_effort: "low" })];
  assert.equal(suggest("screening", models, "big")?.code, "c");
  assert.match(suggest("screening", models, "big")!.reason, /cheapest/);
});

test("unpriced models rank last; none fitting gives null; strong slots get none", () => {
  assert.equal(suggest("brief", [m("x", { input_credits: 0, output_credits: 0 }), m("y")], "")?.code, "y");
  assert.equal(suggest("screening", [m("t", { max_tokens: 500 })], ""), null);
  assert.equal(suggest("writer", [m("y")], ""), null);
});

test("warnings: high effort, too few tokens, same as default, small model as writer", () => {
  const models = [m("h", { reasoning_effort: "high", max_tokens: 800 }), m("big")];
  assert.equal(warnings("screening", { ...none, default: "big", screening: "h" }, models).length, 2);
  assert.equal(warnings("planning", { ...none, default: "big", planning: "big" }, models).length, 1);
  assert.equal(warnings("planning", { ...none, default: "big" }, models).length, 0);
  assert.equal(warnings("writer", { ...none, default: "big", writer: "h", brief: "h" }, models).length, 1);
});

test("usedBy lists the slots a model serves", () => {
  assert.deepEqual(usedBy("a", { ...none, draft: "a", brief: "a" }), ["Draft model", "Brief model"]);
});
