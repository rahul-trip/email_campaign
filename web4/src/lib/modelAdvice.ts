/**
 * Which of staff's models suits a faster-model slot, and what looks mismatched. Pure: the
 * wording is in `src/admin/modelAdvice.data.ts`.
 */
import { SLOTS, WORDS, type SlotKey } from "../admin/modelAdvice.data.ts";

export interface AdvModel {
  code: string;
  label: string;
  max_tokens: number;
  reasoning_effort: string;
  input_credits: number;
  output_credits: number;
}
export type Choices = Record<SlotKey, string>;

const EFFORT: Record<string, number> = { "": 0, low: 1, medium: 2, high: 3 };
const effort = (m: AdvModel) => EFFORT[m.reasoning_effort] ?? 2;
const price = (m: AdvModel) => (m.input_credits || m.output_credits ? m.input_credits + m.output_credits : Infinity);

/** The best of the added models for a small-model slot, or null (none fits, or a strong slot). */
export function suggest(slot: SlotKey, models: AdvModel[], defaultCode: string): { code: string; reason: string } | null {
  const advice = SLOTS[slot];
  if (advice.tier !== "small") return null;
  const fit = models
    .filter((m) => m.code !== defaultCode && effort(m) <= 1 && m.max_tokens >= advice.needsTokens)
    .sort((a, b) => price(a) - price(b) || effort(a) - effort(b) || a.max_tokens - b.max_tokens || a.code.localeCompare(b.code));
  const best = fit[0];
  return best ? { code: best.code, reason: WORDS.suggestedReason(best.label) } : null;
}

/** Warnings for the model chosen in one slot; never blocking. */
export function warnings(slot: SlotKey, chosen: Choices, models: AdvModel[]): string[] {
  const code = chosen[slot];
  const model = models.find((m) => m.code === code);
  if (!model) return [];
  const advice = SLOTS[slot];
  const step = advice.label.toLowerCase();
  const out: string[] = [];
  if (advice.tier === "small") {
    if (effort(model) >= 2) out.push(WORDS.warnHighEffort(model.label, step));
    if (model.max_tokens < advice.needsTokens) out.push(WORDS.warnTokens(model.label, step, model.max_tokens, advice.needsTokens));
    if (chosen.default && code === chosen.default) out.push(WORDS.warnSameAsDefault(model.label, step));
  } else if (slot !== "default") {
    // A strong slot (writer, profile draft, brief) sharing its model with a small slot was given a small model.
    const small = (Object.keys(SLOTS) as SlotKey[]).filter((k) => SLOTS[k].tier === "small" && chosen[k] === code);
    if (small.length) out.push(WORDS.warnStrongSlot(model.label, step, SLOTS[small[0]!].label.toLowerCase()));
    if (model.max_tokens < advice.needsTokens) out.push(WORDS.warnTokens(model.label, step, model.max_tokens, advice.needsTokens));
  }
  return out;
}

/** The slots a model is assigned to, in display order. */
export function usedBy(code: string, chosen: Choices): string[] {
  return (Object.keys(SLOTS) as SlotKey[]).filter((k) => chosen[k] === code).map((k) => SLOTS[k].label);
}
