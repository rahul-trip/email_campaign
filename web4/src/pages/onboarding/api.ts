/** The calls setup makes, in one place: the sender profile, the search (campaign and brief), the setup list. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client, ok, type Schemas } from "../../api/client";
import { markSaved } from "./store";

export type Profile = Record<string, unknown>;
export type Campaign = Schemas["CampaignOut"];

export const str = (v: unknown): string => (typeof v === "string" ? v : "");
export const strs = (v: unknown): string[] => (Array.isArray(v) ? v.map(String).filter(Boolean) : []);
export const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
/** Cap a typed list of one-per-line text the way the server wants it. */
export const lines = (text: string): string[] => text.split("\n").map((l) => l.trim()).filter(Boolean);

// ------------------------------------------------------------------ the sender profile

export const useProfile = () => useQuery({ queryKey: ["sender"], queryFn: async () => (await ok(client.GET("/api/settings/sender-profile"))) as Profile });

/** Saving the profile is also the person confirming it (the server sets `reviewed_at`). */
export function useSaveProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (changes: Schemas["SenderProfileIn"]) => (await ok(client.PUT("/api/settings/sender-profile", { body: changes }))) as Profile,
    onSuccess: (saved) => {
      queryClient.setQueryData(["sender"], saved);
      // A save can settle the job seeker's track, which the suggestions carry.
      for (const key of ["status", "setup", "setup-suggestions"]) void queryClient.invalidateQueries({ queryKey: [key] });
      markSaved();
    },
  });
}

// ------------------------------------------------------------------ the search and its brief

export const useCampaigns = () => useQuery({ queryKey: ["campaigns"], queryFn: () => ok(client.GET("/api/settings/campaigns")), staleTime: 10_000 });
export const activeOf = (all: Campaign[] | undefined): Campaign | undefined => all?.find((c) => c.status === "active") ?? all?.[0];

export type Must = { text: string; weight: number };
export type Brief = {
  summary: string;
  segments: string[];
  regions: string[];
  size_range: string;
  funding_stages: string[];
  must_haves: Must[];
  buying_signals: string[];
  disqualifiers: string[];
  seed_companies?: string[]; // a seller's example customers; a job seeker's brief has none
  size_classes: string[];
  remote: boolean;
};

/** The brief as setup edits it; the rest of the saved brief (keywords, codes...) is kept as it was. */
export function readBrief(raw: unknown): Brief {
  const b = (raw ?? {}) as Record<string, unknown>;
  const must = Array.isArray(b.must_haves)
    ? (b.must_haves as { text?: unknown; weight?: unknown }[]).map((m) => ({ text: str(m.text), weight: Math.min(3, Math.max(1, Number(m.weight) || 1)) })).filter((m) => m.text)
    : [];
  return {
    summary: str(b.summary),
    segments: strs(b.segments),
    regions: strs(b.regions),
    size_range: str(b.size_range),
    funding_stages: strs(b.funding_stages),
    must_haves: must,
    buying_signals: strs(b.buying_signals),
    disqualifiers: strs(b.disqualifiers),
    seed_companies: strs(b.seed_companies),
    size_classes: strs(b.size_classes),
    remote: b.remote === true,
  };
}

export const mergeBrief = (saved: unknown, edited: Brief): Record<string, unknown> => ({ ...((saved ?? {}) as Record<string, unknown>), ...edited });

const refresh = (queryClient: ReturnType<typeof useQueryClient>) => Promise.all(["campaigns", "setup"].map((k) => queryClient.invalidateQueries({ queryKey: [k] })));

/** Create the search, or change it. A change to the brief keeps every part setup does not edit. */
export function useSaveSearch() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ campaign, patch, name }: { campaign?: Campaign; patch: Schemas["CampaignPatch"]; name: string }) => {
      if (campaign) return ok(client.PATCH("/api/settings/campaigns/{campaign_id}", { params: { path: { campaign_id: campaign.id } }, body: patch }));
      return ok(
        client.POST("/api/settings/campaigns", {
          body: { name, target_titles: patch.target_titles ?? [], icp_description: patch.icp_description ?? null, research_questions: patch.research_questions ?? [], min_fit_score: 60, cadence_days: [0, 3, 8] },
        }),
      );
    },
    onSuccess: (saved) => {
      queryClient.setQueryData<Campaign[]>(["campaigns"], (all) => (all?.some((c) => c.id === saved.id) ? all.map((c) => (c.id === saved.id ? saved : c)) : [...(all ?? []), saved]));
      void refresh(queryClient);
      markSaved();
    },
  });
}

/** Have the model draft the brief from the search's text and the profile (one call, up to a minute); `own` is what the person said about their ideal customer, kept in the brief word for word. */
export function useDraftBrief() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, own }: { id: string; own?: Schemas["BriefOwnAnswersIn"] }) => ok(client.POST("/api/settings/campaigns/{campaign_id}/brief/regenerate", { params: { path: { campaign_id: id } }, body: own })),
    // Wait for the refetch: the form opens on the drafted brief, not the empty one it replaced.
    onSuccess: () => refresh(queryClient),
  });
}

/** What makes a brief too thin to finish setup on. The server's `onboarding_gaps` says the same. Advice, never a block. */
export function thinGaps(brief: Brief): string[] {
  const out: string[] = [];
  if (!brief.summary.trim()) out.push("Say in a sentence who you look for: every company is judged against it.");
  if (brief.must_haves.length < 2) out.push("Add at least two must-haves: facts a good match has to meet.");
  if (!brief.disqualifiers.length) out.push("Add a rule-out: who you never sell to, such as competitors or vendors.");
  return out;
}

// ------------------------------------------------------------------ how specific a brief is

export type Level = "broad" | "spot" | "narrow";
/**
 * How many things the brief pins down. The server cannot count matching companies before a search,
 * so this is the honest measure available: the number of constraints, with an "essential"
 * must-have counting double. Step 4 checks it against real examples.
 */
export function specificity(brief: Brief, titles: string[]): { level: Level; points: number; note: string } {
  let points = 0;
  if (brief.segments.length) points += 1;
  if (brief.size_range.trim() || brief.size_classes.length) points += 1;
  if (brief.regions.length || brief.remote) points += 1;
  if (brief.funding_stages.length) points += 1;
  points += Math.min(3, brief.must_haves.length);
  if (brief.buying_signals.length) points += 1;
  if (brief.disqualifiers.length) points += 1;
  if (titles.length) points += 1;
  const essential = brief.must_haves.filter((m) => m.weight >= 3).length;
  const level: Level = points <= 3 ? "broad" : points >= 9 || essential >= 4 ? "narrow" : "spot";
  const note =
    level === "broad"
      ? "Few limits set, so many companies will fit loosely. Add a must-have, a size or a region."
      : level === "narrow"
        ? "Many limits set at once, so few companies will pass. Drop the least important one if the examples are thin."
        : "A good amount of detail. Step 4 checks it against real examples.";
  return { level, points, note: `${note} We cannot count matching companies before a search, so this reflects how much you have pinned down.` };
}

// ------------------------------------------------------------------ the setup list

export type Items = Map<string, Schemas["SetupItemOut"]["status"]>;
export const itemsOf = (list: Schemas["SetupItemOut"][] | undefined): Items => new Map((list ?? []).map((i) => [i.key, i.status]));
/** A warning never blocks (an optional item, such as a postal address while country rules are off). */
export const isDone = (items: Items, ...keys: string[]) => keys.every((k) => items.get(k) === "ok" || items.get(k) === "warning");
