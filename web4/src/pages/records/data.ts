/**
 * Shared reads and helpers for the Records list, one record's page and Needs you. One status model
 * for a person: the server's buckets, named in one set of words (Working, Waiting for you, ...).
 */
import { useQueryClient } from "@tanstack/react-query";
import type { Schemas } from "../../api/client";
import { companyStatus, describe, describeHold, leadStatus } from "../../lib/status";
import type { Kind } from "../../lib/words";

export type Row = Schemas["CompanyRowOut"];
export type Company = Schemas["CompanyOut"];
export type Bucket = Schemas["Bucket"];
export type SearchBag = Record<string, unknown>;

/** The one status model: each tab is one of the API's buckets (or none). */
export type TabKey = "all" | "working" | "waiting" | "held" | "stopped" | "done" | "archived";
export const TAB_BUCKET: Record<TabKey, Bucket | undefined> = {
  all: undefined,
  working: "working",
  waiting: "ready",
  held: "decision",
  stopped: "screened_out",
  done: "done",
  archived: undefined,
};
export const TAB_LABEL: Record<TabKey, string> = { all: "All", working: "Working", waiting: "Waiting for you", held: "Needs a decision", stopped: "Screened out", done: "Done", archived: "Archived" };
export const TAB_ORDER: TabKey[] = ["all", "working", "waiting", "held", "stopped", "done", "archived"];

export const str = (v: unknown): string | undefined => (typeof v === "string" && v ? v : undefined);
export const num = (v: unknown): number | undefined => {
  const n = Number(v);
  return v !== undefined && v !== "" && Number.isFinite(n) ? n : undefined;
};

/** The plain label for what a record is doing now, and which status badge kind fits. */
export function plainStatus(row: Pick<Row, "status" | "bucket" | "failure_kind" | "attempts" | "max_tries" | "hot" | "has_linkedin" | "hold_reason">, kind?: Kind) {
  const info = companyStatus(row, kind);
  const hold = row.hold_reason ? describeHold(row.hold_reason, kind) : null;
  return { label: hold && row.status === "held" ? hold.label : info.label, family: info.family };
}

export const stageOfFailure = (s: string | null | undefined): string => s ?? "other";

/** Every cached read a change can alter. */
export function useRefreshAll() {
  const queryClient = useQueryClient();
  return () => {
    for (const key of ["lead", "timeline", "waterfall", "journey", "linkedin-lead", "proof-page", "companies", "status", "review", "waiting", "usage", "records", "needs", "connections"]) void queryClient.invalidateQueries({ queryKey: [key] });
  };
}

export const statusLabel = (status: string, kind?: Kind) => describe(leadStatus, status, kind).label;

import type { StatusKind } from "../../ui/badges";
import type { Family } from "../../lib/status";

/** The five status families as the kit's icon-and-word badges. */
export const FAMILY_KIND: Record<Family, StatusKind> = { working: "working", attention: "check", good: "verified", stopped: "unknown", error: "fail" };
