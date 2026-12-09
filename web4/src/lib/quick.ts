/** The server's one-tap answers (`quick_answers`) for a suggestion field the draft could not fill. Pure, so it is tested. */
export type QuickSource = { sections?: { fields: { key: string; quick_answers?: { value: unknown; label?: string }[] | null }[] }[] };

export function quickAnswers(source: QuickSource | null | undefined, key: string): { value: string; label: string }[] {
  const field = (source?.sections ?? []).flatMap((s) => s.fields).find((f) => f.key === key);
  return (field?.quick_answers ?? []).map((a) => ({ value: String(a.value), label: a.label ?? String(a.value) }));
}

/** The one-tap answers from `GET /api/setup/quick-answers` (`{track, answers: {years, kind, avoid}}`), which need no draft. */
export type QuickAnswersReply = { answers?: Record<string, { value: unknown; label?: string }[]> } | null | undefined;

export function quickFromReply(reply: QuickAnswersReply, key: string): { value: string; label: string }[] {
  return (reply?.answers?.[key] ?? []).map((a) => ({ value: String(a.value), label: a.label ?? String(a.value) }));
}
