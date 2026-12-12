/**
 * Conversations between a person and the Outbound team (docs/technical/lld/conversations.md): their
 * kinds, statuses and the few words both sides use. The staff's notice board and a person's
 * Settings → Messages read the same rows (`ConversationItemOut`).
 */
import { useQuery } from "@tanstack/react-query";
import { useContext, useEffect, useState } from "react";
import { ApiProblem, client, ok, type Schemas } from "../api/client";
import { CurrentContext } from "../app/session";
import { shortDay } from "./format";
import { poll } from "./poll";

export type ConversationItem = Schemas["ConversationItemOut"];
export type ConversationStatus = "waiting" | "answered" | "done" | "open";

/** The short label of each kind, as a chip on a row. An issue is the platform's own; an invite came from the public page. */
export function kindLabel(item: Pick<ConversationItem, "type" | "kind">): string {
  if (item.type === "issue") return "Platform";
  if (item.type === "invite") return "Invite";
  return KIND_LABEL[item.kind] ?? "Message";
}
const KIND_LABEL: Record<string, string> = {
  credits: "Credits",
  more_time: "More time",
  new_workspace: "New workspace",
  feedback: "Feedback",
  question: "Ask the team",
};

export const STATUS_WORD: Record<string, string> = { waiting: "Waiting", answered: "Answered", done: "Done", open: "Open" };
export const statusWord = (status: string): string => STATUS_WORD[status] ?? status;

/** "11 Dec", or with the year when it is not this one. */
export const askedOn = (iso: string): string => shortDay(iso);

/** A person's own conversations, across their workspaces (Settings → Messages, and the status lines). */
export const useMyConversations = (enabled = true) =>
  useQuery({ queryKey: ["my-conversations"], queryFn: () => ok(client.GET("/api/me/conversations")), enabled, ...poll.lists });

/**
 * The person's latest request of one kind in the workspace they are in, while it is waiting or
 * answered. A done one is history and says nothing more on the page it was asked from.
 */
export function useMyRequest(kind: "credits" | "more_time") {
  const workspaceId = useContext(CurrentContext)?.workspace.id;
  const mine = useMyConversations(Boolean(workspaceId));
  const found = (mine.data ?? []).filter((c) => c.type === "conversation" && c.kind === kind && c.workspace_id === workspaceId).sort((a, b) => b.created_at.localeCompare(a.created_at))[0];
  return { request: found && found.status !== "done" ? found : undefined, loading: mine.isLoading };
}

/** The 409 the server gives when the same kind of request is already waiting, with that conversation's id. */
export const alreadyWaiting = (error: unknown): boolean => error instanceof ApiProblem && error.status === 409 && error.code === "already_waiting";

/** Where a person reads one conversation: Settings → Messages, opened on it. */
export const threadSearch = (id: string) => ({ tab: "messages", thread: id });

/**
 * What a person types into a message box, kept in the tab as they type (sessionStorage), so a reload
 * or a wander to another page never loses it. `clear` once it is sent.
 */
export function useDraft(key: string): [string, (text: string) => void, () => void] {
  const storeKey = `outbound.web4.draft.${key}`;
  const read = () => {
    try {
      return sessionStorage.getItem(storeKey) ?? "";
    } catch {
      return "";
    }
  };
  const [text, setText] = useState(read);
  // Another thread or box: its own draft.
  useEffect(() => setText(read()), [storeKey]); // eslint-disable-line react-hooks/exhaustive-deps
  const save = (next: string) => {
    setText(next);
    try {
      if (next) sessionStorage.setItem(storeKey, next);
      else sessionStorage.removeItem(storeKey);
    } catch {
      // Storage may be blocked; the text stays in the box for this visit.
    }
  };
  return [text, save, () => save("")];
}
