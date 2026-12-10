/**
 * Every word staff read about which model suits which step (Admin, AI models). Change the wording
 * here; the logic that ranks and warns is in `src/lib/modelAdvice.ts`.
 *
 * `needsTokens` is the smallest Max tokens a model should have for the step. Reasoning tokens
 * count against it, so it is the reply plus room to think. Screening replies are short JSON lists
 * for ten companies; the profile draft is a long structured answer (about 3-4k tokens).
 *
 * The profile draft and the brief are "strong" (owner, 2026-12-11): every later step builds on them,
 * and they run about once per workspace or campaign, so a strong model costs little there.
 */
export type SlotKey = "default" | "writer" | "extract" | "draft" | "screening" | "planning" | "brief";
export type Tier = "small" | "strong";

export interface SlotAdvice {
  label: string;
  tier: Tier;
  /** One line under the select: what the step does and what size of model suits it. */
  recommended: string;
  /** Why that tier, in one sentence; also the tooltip of the Suggested badge. */
  reason: string;
  /** What it costs if the model is wrong. */
  ifWrong: string;
  /** When not to use a small model for this step. */
  notSmall: string;
  needsTokens: number;
}

export const SLOT_ORDER: SlotKey[] = ["default", "writer", "extract", "draft", "screening", "planning", "brief"];

export const SLOTS: Record<SlotKey, SlotAdvice> = {
  default: {
    label: "Default model",
    tier: "strong",
    recommended: "Recommended: your strongest model, moderate reasoning, 4,000+ tokens. Fit scoring, rule-outs and claim checks use it.",
    reason: "Strong: a wrong answer silently drops a good lead or lets an invented claim through.",
    ifWrong: "Good leads are lost or an invented claim is sent.",
    notSmall: "Do not use a small model here.",
    needsTokens: 4000,
  },
  writer: {
    label: "Writing model",
    tier: "strong",
    recommended: "Recommended: a strong model, no or low reasoning, 4,000+ tokens. It writes what people send.",
    reason: "Strong: this is the text the person sends.",
    ifWrong: "A poor email goes out under the person's name.",
    notSmall: "Do not use a small model here.",
    needsTokens: 4000,
  },
  extract: {
    label: "Research model",
    tier: "small",
    recommended: "Recommended: small and fast, low reasoning, 3,000+ tokens. Copies facts out of page text. Leave as the default if unsure.",
    reason: "Small: copies facts out of page text.",
    ifWrong: "A fact is missed or misread, which the fit step may then score on.",
    notSmall: "Keep the default for pages that are long or badly formatted.",
    needsTokens: 3000,
  },
  draft: {
    label: "Draft model",
    tier: "strong",
    recommended: "Recommended: leave unset, so your strongest model drafts the profile; 4,000+ tokens. It runs about once per workspace.",
    reason: "Strong: the profile is what every lead is found, scored and written from, and a strong model costs little here.",
    ifWrong: "Details from the résumé or site are lost, and every later step works from a thinner profile.",
    notSmall: "Do not use a small model here.",
    needsTokens: 4000,
  },
  screening: {
    label: "Screening model",
    tier: "small",
    recommended: "Recommended: small and fast, low reasoning, 1,500+ tokens. Replies are short JSON lists for ten companies at a time.",
    reason: "Small: it only says fit or not fit on short company summaries, there are many of them, and fit is scored again later.",
    ifWrong: "A company is wrongly kept or left out of the candidate list; the full fit check still runs on every lead.",
    notSmall: "Keep the default when the brief has many subtle must-haves.",
    needsTokens: 1500,
  },
  planning: {
    label: "Planning model",
    tier: "small",
    recommended: "Recommended: small and fast, low reasoning, 1,500+ tokens. It writes a few search queries.",
    reason: "Small: it writes a few search queries; a wrong one costs a little.",
    ifWrong: "A weaker search or two; the next run tries other angles.",
    notSmall: "Keep the default if searches keep coming back off-topic.",
    needsTokens: 1500,
  },
  brief: {
    label: "Brief model",
    tier: "strong",
    recommended: "Recommended: leave unset, so your strongest model drafts the ideal-customer brief; 2,500+ tokens. It runs about once per campaign.",
    reason: "Strong: discovery searches, screens and scores every company against this brief.",
    ifWrong: "A generic brief: discovery finds and keeps the wrong companies.",
    notSmall: "Do not use a small model here.",
    needsTokens: 2500,
  },
};

export const WORDS = {
  heading: "Faster models for simple steps",
  headingNote: "Each of these uses its model's own temperature, max tokens and reasoning effort. Unset: the default model is used.",
  onboardingHeading: "Onboarding: profile and brief",
  onboardingNote: "Every lead is found, scored and written from these two drafts. Leave them unset to use the default model, or pick another strong one; each uses its model's own settings.",
  suggested: "Suggested",
  none: "Add a small, fast model first",
  addModel: "Add a model",
  suggestedReason: (label: string) => `${label}: cheapest of your models with low reasoning effort and enough tokens for this step.`,
  warnHighEffort: (label: string, step: string) =>
    `${label} reasons at a high or medium effort, so ${step} will be slower and dearer. Lower the effort in this model's settings.`,
  warnTokens: (label: string, step: string, have: number, need: number) =>
    `${label} allows ${have.toLocaleString()} tokens; ${step} needs about ${need.toLocaleString()}. Replies may be cut off (see the notice board). Raise Max tokens in this model's settings.`,
  warnSameAsDefault: (label: string, step: string) => `${label} is also the default model, so ${step} gains no speed or saving. Choose a smaller model or leave this unset.`,
  warnStrongSlot: (label: string, step: string, smallStep: string) =>
    `${label} is also used for ${smallStep}, a step for small, fast models. Use a strong model for ${step}, or leave it unset.`,
  usedBy: "Used for",
};
