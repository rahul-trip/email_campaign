/**
 * Shared by the Needs you cards: one way to run an action (the server's own words on a refusal),
 * where a hold happened, and how the next automatic try reads.
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { client, ok, type Schemas } from "../../api/client";
import { useToast } from "../../ui/overlay";
import { useRefreshAll, type Row } from "../records/data";

export const POLICY_HOLDS = new Set(["country_unknown", "consent_required", "entity_unknown"]);

/** Run one write. `run` may return its own message (say, when the server skipped the row). */
export function useAct() {
  const toast = useToast();
  const refresh = useRefreshAll();
  return useMutation({
    mutationFn: async (a: { run: () => Promise<unknown>; done: string }) => {
      const answer = await a.run();
      return typeof answer === "string" ? answer : a.done;
    },
    onSuccess: (message) => toast({ message }),
    // A 409 carries the reason ("Nothing has changed since it was held ..."): show it as it is.
    onError: (error) => toast({ tone: "error", message: error instanceof Error && error.message ? error.message : "That didn't go through." }),
    onSettled: () => refresh(),
  });
}

export const releaseHold = (id: string, resume_to?: Schemas["CompanyStatus"]) =>
  ok(client.POST("/api/companies/{company_id}/release-hold", { params: { path: { company_id: id } }, body: resume_to ? { resume_to } : {} }));

export const findEmailAgain = async (ids: string[]) => {
  const answer = await ok(client.POST("/api/companies/find-email-again", { body: { company_ids: ids.slice(0, 200) } }));
  return answer.asked ? undefined : "Nothing to look for: it has moved on since this page loaded.";
};

export type PolicyStage = Schemas["PolicyStage"];

/** The status a lead was in when it was held, and the country check that belongs to it. */
const STAGE_FROM: Record<string, PolicyStage> = { researched: "gate", qualified: "contacts", contacts_found: "email", email_ready: "copy", approved: "deliver" };

/** The step that held a lead, read from its history (as the server itself does). Null: not known. */
export function useHeldAt(company: Row, enabled: boolean) {
  const query = useQuery({
    queryKey: ["needs", "held-at", company.id, company.row_version],
    enabled,
    queryFn: () => ok(client.GET("/api/companies/{company_id}/timeline", { params: { path: { company_id: company.id } } })),
  });
  const held = [...(query.data ?? [])].reverse().find((e) => e.entity_type === "company" && e.entity_id === company.id && e.type === "status_changed" && e.data.to === "held");
  return STAGE_FROM[String(held?.data.from)] ?? null;
}

/** "today 15:30", "tomorrow 09:00", "3 Dec 15:30"; a time that has passed is "due now". */
export function nextTry(iso: string, now = new Date()): string {
  const at = new Date(iso);
  if (at.getTime() <= now.getTime()) return "due now";
  const time = at.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  const tomorrow = new Date(now);
  tomorrow.setDate(now.getDate() + 1);
  if (at.toDateString() === now.toDateString()) return `today ${time}`;
  if (at.toDateString() === tomorrow.toDateString()) return `tomorrow ${time}`;
  return `${at.toLocaleDateString("en-GB", { day: "numeric", month: "short" })} ${time}`;
}
