import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { ago, credits, moment } from "../../lib/format";
import { describe, messageState } from "../../lib/status";
import { useKind } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { StatusBadge } from "../../ui/badges";
import { Block, buttonClass, ErrorState } from "../../ui/core";
import { activityLines, keptValues } from "./activity";
import { FAMILY_KIND, type Company } from "./data";

type Event = Schemas["TimelineOut"];
type Message = Schemas["MessageOut"];

const RESULT: Record<string, string> = { hit: "Done", miss: "Nothing found", error: "Failed", cache_hit: "Reused, no cost", blocked_by_cap: "Stopped by a limit" };
const GOOD = new Set(["valid", "verified", "found", "done"]);

const sub = "mb-2 text-body font-semibold text-ink";

/**
 * The record's paper trail, folded by default: every vendor and model call in plain words, the
 * values you set that the engine was not allowed to change, when it next tries by itself, the
 * messages written so far and the activity.
 */
export function DetailsFold({ company, events, eventsState, messages, names, campaigns, archived }: { company: Company; events: Event[]; eventsState: { isPending: boolean; isError: boolean; refetch: () => unknown }; messages: Message[]; names: Record<string, string>; campaigns: Record<string, string>; archived?: boolean }) {
  const { words } = useMode();
  const kind = useKind();
  const [open, setOpen] = useState(false);
  const [small, setSmall] = useState(false);
  const journey = useQuery({
    queryKey: ["journey", company.id],
    enabled: open,
    queryFn: () => ok(client.GET("/api/companies/{company_id}/journey", { params: { path: { company_id: company.id } } })),
  });
  const kept = keptValues(events, company as unknown as Record<string, unknown>, campaigns);
  const calls = (journey.data?.stages ?? []).flatMap((s) => s.calls.map((c) => ({ ...c, step: s.label })));
  const lines = activityLines(events, names, company.fit_score, kind, small);
  return (
    <details className="card" open={open} onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}>
      <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-3 px-5 py-4 [&::-webkit-details-marker]:hidden">
        <h2 className="text-title font-semibold text-ink">Details</h2>
        <ChevronDown className={`size-5 text-muted transition-transform duration-150 ${open ? "rotate-180" : ""}`} aria-hidden />
      </summary>
      <div className="space-y-5 px-5 pb-5">
        <div>
          <h3 className={sub}>Vendor and model calls</h3>
          {journey.isPending ? (
            <Block className="h-24" />
          ) : journey.isError ? (
            <ErrorState title="We couldn't load the calls" onRetry={() => void journey.refetch()} />
          ) : calls.length === 0 ? (
            <p className="text-small text-muted">No calls yet.</p>
          ) : (
            <div className="relative overflow-x-auto rounded-lg border border-line">
              <table className="w-full min-w-[32rem] text-left text-body">
                <thead className="bg-surface-2 text-small text-ink-2">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-semibold">Step</th>
                    <th scope="col" className="px-3 py-2 font-semibold">What it asked</th>
                    <th scope="col" className="px-3 py-2 font-semibold">Result</th>
                    <th scope="col" className="px-3 py-2 text-right font-semibold">Credits</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {calls.map((c, i) => {
                    const result = c.got?.trim() || RESULT[c.outcome] || "Done";
                    return (
                      <tr key={i}>
                        <td className="px-3 py-2.5 font-semibold text-ink">{c.step}</td>
                        <td className="px-3 py-2.5 text-ink-2">{c.asked?.trim() || "Not recorded"}</td>
                        <td className={`px-3 py-2.5 ${GOOD.has(result.toLowerCase()) ? "text-good" : c.outcome === "error" ? "text-error" : "text-ink"}`}>{result}</td>
                        <td className="tnum px-3 py-2.5 text-right text-ink">{credits(c.credits_milli, false)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {kept.length > 0 && (
          <div className="rounded-lg border border-line bg-surface-2 px-4 py-3">
            <h3 className="mb-1 text-label font-semibold tracking-wide text-muted uppercase">Your values kept</h3>
            <ul className="space-y-1 text-body text-ink">
              {kept.map((k) => (
                <li key={k.field}>
                  {k.label} — yours: {k.yours} · the engine found: {k.found} (kept yours)
                </li>
              ))}
            </ul>
          </div>
        )}

        {company.next_action_at && <p className="text-small text-ink-2">Next automatic retry: {moment(company.next_action_at)}</p>}

        {messages.length > 0 && (
          <div>
            <h3 className={sub}>{words.messages}</h3>
            <ul className="space-y-2">
              {messages.map((m) => {
                const info = describe(messageState, m.state, kind);
                return (
                  <li key={m.id}>
                    <details className="rounded-lg border border-line">
                      <summary className="flex min-h-11 cursor-pointer flex-wrap items-center gap-2 px-3 py-2">
                        <span className="min-w-0 flex-1 truncate text-body font-semibold text-ink">{m.subject}</span>
                        <StatusBadge kind={FAMILY_KIND[info.family]} label={info.label} />
                        {m.created_at && <span className="text-small text-muted">written {ago(m.created_at)}</span>}
                        {m.state === "generated" && !archived && (
                          <Link to="/review" search={{ message: m.id } as never} onClick={(e) => e.stopPropagation()} className={buttonClass("tertiary", "sm")}>
                            Open to review
                          </Link>
                        )}
                      </summary>
                      <pre className="border-t border-line p-3 font-sans text-body leading-relaxed whitespace-pre-wrap text-ink-2">{m.final_body ?? m.generated_body}</pre>
                    </details>
                  </li>
                );
              })}
            </ul>
          </div>
        )}

        <div>
          <h3 className={sub}>Activity</h3>
          {eventsState.isError ? (
            <ErrorState onRetry={() => void eventsState.refetch()} />
          ) : eventsState.isPending ? (
            <Block className="h-24" />
          ) : lines.length === 0 ? (
            <p className="text-small text-muted">Nothing has happened yet.</p>
          ) : (
            <ol className="space-y-2 border-l border-line pl-4">
              {lines.map((l, i) => (
                <li key={i}>
                  <div className="text-body text-ink">
                    {l.text}
                    {l.count > 1 && <span className="text-muted"> ×{l.count}</span>}
                  </div>
                  <div className="text-label text-muted">{moment(l.at)}</div>
                </li>
              ))}
            </ol>
          )}
          <button type="button" onClick={() => setSmall(!small)} className="mt-3 min-h-6 text-small font-semibold text-primary hover:underline">
            {small ? "Hide small steps" : "Show small steps"}
          </button>
        </div>
      </div>
    </details>
  );
}
