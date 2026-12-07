/**
 * The one stage tracker both modes share: Discovery, Research, Qualification, Contact lookup, Copy,
 * Human review, Mailbox draft. A lead has one status at a time, so each stage's number is how many
 * leads sit in it right now (`GET /api/status` → `by_status`), not how many passed through it.
 * Discovery has no lead status of its own (companies are candidates until they pass), so it has no number.
 */
export type Stage = { id: string; label: string; statuses: readonly string[] | null };

export const STAGES: readonly Stage[] = [
  { id: "discovery", label: "Discovery", statuses: null },
  { id: "research", label: "Research", statuses: ["new"] },
  { id: "qualification", label: "Qualification", statuses: ["researched"] },
  { id: "contact", label: "Contact lookup", statuses: ["qualified", "contacts_found"] },
  { id: "copy", label: "Copy", statuses: ["email_ready", "held"] },
  { id: "review", label: "Human review", statuses: ["copy_ready"] },
  { id: "mailbox", label: "Mailbox draft", statuses: ["approved", "in_sequence", "replied", "completed"] },
];

export function stageCounts(byStatus: Record<string, number>): (number | null)[] {
  return STAGES.map((s) => (s.statuses ? s.statuses.reduce((n, status) => n + (byStatus[status] ?? 0), 0) : null));
}
