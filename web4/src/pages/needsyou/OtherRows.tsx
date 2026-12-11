/** Failed steps, work waiting for credits, and added rows whose website needs a yes. */
import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { AlertCircle, Coins, Globe, UserX } from "lucide-react";
import { useState } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { moment, plainError, words as enumWords } from "../../lib/format";
import { useMode } from "../../mode/ModeContext";
import { Button, buttonClass, Card } from "../../ui/core";
import { Input } from "../../ui/form";
import { useToast } from "../../ui/overlay";
import type { Row } from "../records/data";
import { useAct } from "./act";
import { NeedCard, Pill } from "./parts";

const STEP: Record<string, string> = { research: "research", gate: "the fit check", contacts: "finding people", email: "finding an address", copy: "writing", deliver: "the mailbox" };

/** Why it failed. A job seeker reads it with their own words: the hiring manager, a work address. */
function failure(c: Row, job: boolean, contact: string): string {
  if (c.failure_kind === "no_person") return job ? `No ${contact.toLowerCase()} found.` : "No one right to write to was found.";
  if (c.failure_kind === "no_email") {
    if (!job) return "No address could be proven.";
    // The person is named in the line of facts below, so it is not said twice.
    return "Their work address can't be verified.";
  }
  return `Stopped at ${STEP[c.failed_stage ?? ""] ?? "a step"}${plainError(c.last_error) ? `: ${plainError(c.last_error)}` : "."}`;
}

/** "Try 2 of 5 · next try 7 Dec, 14:30": how many tries it has had and when the engine tries again by itself. */
function tries(c: Row): string | null {
  const max = c.max_tries ?? 0;
  if (!max) return null;
  const tried = `Try ${Math.min(c.attempts ?? 0, max)} of ${max}`;
  if ((c.attempts ?? 0) >= max) return `${tried} · no more automatic tries`;
  if (!c.next_action_at) return tried;
  return `${tried} · ${new Date(c.next_action_at) > new Date() ? `next try ${moment(c.next_action_at)}` : "next try due"}`;
}

export function FailedCard({ company: c, readOnly, stopped }: { company: Row; readOnly: boolean; stopped: boolean }) {
  const act = useAct();
  const { mode, words } = useMode();
  const job = mode === "job";
  // For a job seeker, nobody to write to is a contact problem to solve, not a broken step (ADR 0036).
  const contactProblem = job && (c.failure_kind === "no_person" || c.failure_kind === "no_email");
  return (
    <NeedCard
      company={c}
      pill={contactProblem ? { icon: UserX, label: "Contact problem", tone: "attention" } : { icon: AlertCircle, label: "Failed", tone: "error" }}
      why={failure(c, job, words.contact)}
      note={tries(c)}
      actions={
        readOnly ? null : (
          <>
            {c.failure_kind === "no_person" && (
              <Link to="/leads/$companyId" params={{ companyId: c.id }} hash="people" className={buttonClass("secondary", "sm")}>
                Find someone by role
              </Link>
            )}
            {c.failure_kind === "no_email" && c.has_linkedin && (
              <Link to="/linkedin" search={{ company: c.id } as never} className={buttonClass("secondary", "sm")}>
                Use LinkedIn path
              </Link>
            )}
            <Button size="sm" busy={act.isPending} onClick={() => act.mutate({ run: () => ok(client.POST("/api/companies/{company_id}/retry", { params: { path: { company_id: c.id } } })), done: stopped ? "Queued. It waits until the engine starts." : "Queued. It tries again shortly." })}>
              Try again
            </Button>
          </>
        )
      }
    />
  );
}

export function CreditCard({ company: c, readOnly }: { company: Row; readOnly: boolean }) {
  const act = useAct();
  const step = STEP[c.credit_wait_step ?? ""] ?? (c.credit_wait_step ? enumWords(c.credit_wait_step) : "its next step");
  return (
    <NeedCard
      company={c}
      pill={{ icon: Coins, label: "Waiting for credits", tone: "neutral" }}
      why={`Paused before ${step}, waiting for AI credits.`}
      actions={
        readOnly ? null : (
          <Button size="sm" busy={act.isPending} onClick={() => act.mutate({ run: () => ok(client.POST("/api/companies/{company_id}/resume", { params: { path: { company_id: c.id } } })), done: "Resumed." })}>
            Resume
          </Button>
        )
      }
    />
  );
}

export function WebsiteRow({ row, readOnly, onDone }: { row: Schemas["WaitingRowOut"]; readOnly: boolean; onDone: () => void }) {
  const { words } = useMode();
  const toast = useToast();
  const [domain, setDomain] = useState("");
  const chosen = domain.trim() || row.resolved_domain || "";
  const confirm = useMutation({
    mutationFn: () => ok(client.POST("/api/targets/{row_id}/confirm", { params: { path: { row_id: row.id } }, body: { domain: chosen } })),
    onSuccess: () => {
      onDone();
      toast({ message: `Confirmed ${chosen}.` });
    },
    onError: () => toast({ tone: "error", message: "We couldn't confirm that website. Check it and try again." }),
  });
  const typed = Object.entries(row.raw).filter(([, v]) => v).map(([k, v]) => `${enumWords(k)}: ${String(v)}`).join(" · ");
  return (
    <li>
      <Card className="flex flex-wrap items-center gap-4 p-4 sm:p-6">
        <div className="min-w-0 flex-1 basis-56">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="min-w-0 text-heading font-semibold break-words text-ink">{typed || `${words.record} without details`}</span>
            <Pill icon={Globe} label={row.resolved_domain ? "Website unsure" : "Website unknown"} tone="neutral" />
          </div>
          <p className="mt-1 text-body text-ink-2">
            {row.resolved_domain ? `Best guess ${row.resolved_domain}${row.resolution_confidence != null ? `, ${Math.round(row.resolution_confidence * 100)}% sure` : ""}.` : "We couldn't confirm their website."}
          </p>
        </div>
        {!readOnly && (
          <>
            <Input aria-label="Website for this row" placeholder={row.resolved_domain ? "Or type the right website" : "Paste website"} value={domain} onChange={(e) => setDomain(e.target.value)} className="sm:max-w-64" />
            <Button busy={confirm.isPending} disabled={!chosen} onClick={() => confirm.mutate()}>
              {domain.trim() ? "Use this website" : row.resolved_domain ? `Yes, ${row.resolved_domain}` : "Confirm"}
            </Button>
          </>
        )}
      </Card>
    </li>
  );
}
