/**
 * What each action on the notice board sends, as a deferred call for the Undo toast (`undo.tsx`).
 * Granting credits or more time also closes the conversation, after the reply if one was written, so
 * the row leaves the list as the person's answer goes out; a later message from them opens it again.
 */
import { useQuery } from "@tanstack/react-query";
import { client, ok, type Schemas } from "../../api/client";
import type { ConversationItem } from "../../lib/conversations";
import { shortDay } from "../../lib/format";
import type { Deferred } from "./undo";

type Customer = Schemas["CustomerRowOut"];
const DAY_MS = 86_400_000;
// Sent even if the page closes first (see undo.tsx).
const KEEP = { keepalive: true } as const;

const path = (id: string) => ({ params: { path: { conversation_id: id } }, ...KEEP });
const who = (item: ConversationItem) => item.workspace_name ?? "the customer";

async function replyThenClose(id: string, reply: string) {
  if (reply.trim()) await ok(client.POST("/api/admin/conversations/{conversation_id}/reply", { ...path(id), body: { body: reply.trim() } }));
  await ok(client.POST("/api/admin/conversations/{conversation_id}/done", path(id)));
}

export const grant = (item: ConversationItem, amount: number, reply = ""): Deferred => ({
  message: `Granted ${amount.toLocaleString()} credits to ${who(item)}`,
  ids: [item.id],
  run: async () => {
    await ok(client.POST("/api/admin/conversations/{conversation_id}/grant-credits", { ...path(item.id), body: { amount } }));
    await replyThenClose(item.id, reply);
  },
});

export const extend = (item: ConversationItem, until: Date, reply = ""): Deferred => ({
  message: `Extended ${who(item)} to ${shortDay(until.toISOString())}`,
  ids: [item.id],
  run: async () => {
    await ok(client.POST("/api/admin/conversations/{conversation_id}/extend", { ...path(item.id), body: { until: until.toISOString() } }));
    await replyThenClose(item.id, reply);
  },
});

export const approveWorkspace = (item: ConversationItem, body: Schemas["ApproveConversationIn"]): Deferred => ({
  message: `Made the workspace ${body.name ?? ""}`.trim(),
  ids: [item.id],
  run: () => ok(client.POST("/api/admin/conversations/{conversation_id}/approve-workspace", { ...path(item.id), body })),
});

export const approveInvite = (item: ConversationItem, email?: string): Deferred => ({
  message: email ? `Invitation sent to ${email}` : "Invitation sent",
  ids: [item.id],
  run: () => ok(client.POST("/api/admin/invite-requests/{request_id}/approve", { params: { path: { request_id: item.id } }, ...KEEP })),
});

/** Close without an answer. An issue is dismissed; an invite request cannot be "done", only approved or dismissed. */
function closeOne(item: ConversationItem, how: "done" | "dismiss", reason?: string): Promise<unknown> {
  if (item.type === "issue") return ok(client.POST("/api/admin/notice-board/{notice_id}/dismiss", { params: { path: { notice_id: item.id } }, ...KEEP }));
  if (item.type === "invite") return ok(client.POST("/api/admin/invite-requests/{request_id}/dismiss", { params: { path: { request_id: item.id } }, body: { reason: reason || null }, ...KEEP }));
  if (how === "done") return ok(client.POST("/api/admin/conversations/{conversation_id}/done", path(item.id)));
  return ok(client.POST("/api/admin/conversations/{conversation_id}/dismiss", { ...path(item.id), body: { reason: reason || null } }));
}

export const canBeDone = (item: ConversationItem) => item.type !== "invite";

/** Done or Dismiss for one row or several, one call per row. */
export function close(items: ConversationItem[], how: "done" | "dismiss", reason?: string): Deferred {
  const n = items.length;
  const what = how === "done" ? "Marked done" : "Dismissed";
  return {
    message: n === 1 ? `${what}: ${items[0]!.title}` : `${what}: ${n} items`,
    ids: items.map((i) => i.id),
    run: async () => {
      // One call per row; every one is tried, and a refusal is reported once.
      const results = await Promise.allSettled(items.map((i) => closeOne(i, how, reason)));
      const failed = results.find((r) => r.status === "rejected");
      if (failed) throw (failed as PromiseRejectedResult).reason;
    },
  };
}

/** From the later of now and the end of access, as the console's Extend dialog counts. */
export function extendedBy(customer: Customer | undefined, days: number): Date {
  const end = customer?.access_until ? new Date(customer.access_until).getTime() : 0;
  const base = Math.max(Date.now(), end);
  const until = new Date(base + days * DAY_MS);
  until.setHours(23, 59, 59, 0);
  return until;
}

/** Every customer's row, by id: plan, credits and access for the panel's first lines and the quick actions. */
export function useCustomers() {
  const query = useQuery({ queryKey: ["admin", "customers", "all"], queryFn: () => ok(client.GET("/api/admin/customers", { params: { query: {} } })), staleTime: 60_000 });
  const byId = new Map((query.data ?? []).map((c) => [c.id, c]));
  return byId;
}

/** "Starter · 2,000 a month · 86 left · renews 1 Jan": the plan and its credits, never seats. */
export function planLine(c: Customer | undefined): string {
  if (!c) return "";
  const parts = [c.plan_name];
  if (c.credits.monthly != null) parts.push(`${c.credits.monthly.toLocaleString()} a month`);
  if (c.credits.remaining_milli != null) parts.push(`${Math.floor(c.credits.remaining_milli / 1000).toLocaleString()} left`);
  parts.push(`renews ${shortDay(c.period_end)}`);
  return parts.join(" · ");
}

/** "Free · access ends 14 Dec (in 3 days)". */
export function accessLine(c: Customer | undefined): string {
  if (!c) return "";
  if (c.access === "read_only") return `${c.plan_name} · access ended${c.access_until ? ` on ${shortDay(c.access_until)}` : ""}`;
  if (!c.access_until) return `${c.plan_name} · no end date`;
  const days = Math.ceil((new Date(c.access_until).getTime() - Date.now()) / DAY_MS);
  return `${c.plan_name} · access ends ${shortDay(c.access_until)}${days >= 0 ? ` (in ${days === 1 ? "1 day" : `${days} days`})` : ""}`;
}
