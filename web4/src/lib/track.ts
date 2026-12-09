/**
 * A job seeker's track, and what the server suggests for it (`GET /api/setup/suggestions`). The
 * generated client may not name `track` yet, so it is typed here. Anything unknown is engineering.
 */
import { useQuery } from "@tanstack/react-query";
import { client, ok } from "../api/client";
import { useCurrent, useIsAdmin } from "../app/session";
import { quickAnswers, type QuickSource } from "./quick";
import { useSetup } from "./setup";
import { TRACK_WORDS, type Track } from "./words";

/** An employer the notes should not go to. Keys the server adds are kept and sent back. */
export type AvoidCompany = { name: string; domain: string; relation: "current" | "former"; avoid: boolean; [key: string]: unknown };
/** A name internal to an employer, and the words used in its place. */
export type PrivateTerm = { term: string; safe_phrase: string; quote: string; [key: string]: unknown };

export const avoidOf = (v: unknown): AvoidCompany[] => (Array.isArray(v) ? (v as AvoidCompany[]) : []);
export const termsOf = (v: unknown): PrivateTerm[] => (Array.isArray(v) ? (v as PrivateTerm[]) : []);

type Suggested = { track?: Track; sections?: { fields: { key: string; suggestions: { value: unknown; preselect?: boolean }[]; quick_answers?: { value: unknown; label?: string }[] | null }[] }[] } & QuickSource;

/** The private terms a text says: whole words, any case, as the server matches them. */
export function saidIn(text: string, terms: PrivateTerm[]): string[] {
  const said = (term: string) => {
    const words = term.trim().split(/\s+/).map((x) => x.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    return new RegExp(`(?<![\\p{L}\\p{N}_])${words.join("\\s+")}(?![\\p{L}\\p{N}_])`, "iu").test(text);
  };
  return terms.map((t) => t.term).filter(said);
}

export function useTrack() {
  const { workspace } = useCurrent();
  const admin = useIsAdmin(); // the suggestions are read by who may write the profile
  const seeker = workspace.kind === "job_seeker";
  const suggested = useQuery({
    queryKey: ["setup-suggestions", workspace.id],
    queryFn: async () => ((await ok(client.GET("/api/setup/suggestions"))) as Suggested | undefined) ?? null,
    enabled: seeker && admin,
    retry: false,
    staleTime: 60_000,
  });
  // One-tap answers need no draft: the suggestions are 204 once the draft is gone.
  const quickAnswersQuery = useQuery({
    queryKey: ["setup-quick-answers", workspace.id],
    queryFn: async () => ((await ok(client.GET("/api/setup/quick-answers"))) as { answers?: Record<string, { value: unknown; label?: string }[]> } | undefined) ?? null,
    enabled: seeker && admin,
    retry: false,
    staleTime: 60_000,
  });
  const profile = useQuery({ queryKey: ["sender"], queryFn: () => ok(client.GET("/api/settings/sender-profile")), enabled: seeker });
  const setup = useSetup(); // the stored track, which outlasts the draft
  const saved = profile.data as Record<string, unknown> | undefined;
  // A draft is not kept for ever: the two lists only a corporate profile holds say the same.
  const corporate = seeker && (suggested.data?.track === "corporate" || (setup.data as { track?: Track } | undefined)?.track === "corporate" || (!suggested.data && (avoidOf(saved?.avoid_companies).length > 0 || termsOf(saved?.private_terms).length > 0)));
  const track: Track = corporate ? "corporate" : "engineering";
  /** The server's suggestions for one field, on the corporate track only. */
  const values = (key: string): string[] =>
    corporate ? (suggested.data?.sections ?? []).flatMap((s) => s.fields).filter((f) => f.key === key).flatMap((f) => f.suggestions.map((x) => String(x.value))) : [];
  /** The ones the server ticks for the person (rules in `domain/suggestions.py`), corporate only. */
  const picked = (key: string): string[] =>
    corporate ? (suggested.data?.sections ?? []).flatMap((s) => s.fields).filter((f) => f.key === key).flatMap((f) => f.suggestions.filter((x) => x.preselect).map((x) => String(x.value))) : [];
  // The few titles the server ticks, on either track (never more than four).
  const ticked = (key: string): string[] =>
    (suggested.data?.sections ?? []).flatMap((s) => s.fields).filter((f) => f.key === key).flatMap((f) => f.suggestions.filter((x) => x.preselect).map((x) => String(x.value)));
  const words = TRACK_WORDS[track];
  return {
    suggested: values,
    picked,
    track,
    corporate,
    words,
    /** One-tap answers for a field the draft left blank (years, kind of company, avoid). */
    quick: (key: string) => {
      const drafted = quickAnswers(suggested.data, key);
      if (drafted.length) return drafted;
      return (quickAnswersQuery.data?.answers?.[key] ?? []).map((a) => ({ value: String(a.value), label: a.label ?? String(a.value) }));
    },
    pending: suggested.isLoading || profile.isLoading,
    privateTerms: termsOf(saved?.private_terms),
    roles: (base: string[]) => [...new Set([...values("roles_sought"), ...base])],
    writeTo: ticked("target_titles").length ? ticked("target_titles") : words.writeTo,
    titleOptions: [...new Set([...values("target_titles"), ...words.titleOptions])],
    titleGroups: words.titleGroups,
  };
}
