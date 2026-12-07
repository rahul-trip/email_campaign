import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { ago, credits, moment } from "../../lib/format";
import { describe, messageState, serviceName } from "../../lib/status";
import { useCurrent } from "../../app/session";
import { useKind } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { StatusBadge } from "../../ui/badges";
import { Block, buttonClass, ErrorState } from "../../ui/core";
import { activityLines, keptValues, type Tone } from "./activity";
import { openJourney, resultOf, resultTone } from "./calls";
import { FAMILY_KIND, type Company } from "./data";

type Event = Schemas["TimelineOut"];
type Message = Schemas["MessageOut"];


const sub = "mb-2 text-body font-semibold text-ink";
const DOT: Record<Tone, string> = { good: "bg-good-dot", attention: "bg-attention-dot", error: "bg-error-dot", plain: "bg-line-strong" };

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
  const me = useCurrent().me.user.id;
  const lines = activityLines(events, names, company.fit_score, kind, small, me);
  const total = calls.reduce((sum, c) => sum + c.credits_milli, 0);
  return (
    <details className="card" open={open} onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)}>
      <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-3 px-5 py-4 [&::-webkit-details-marker]:hidden">
        <h2 className="text-title font-semibold text-ink">Details</h2>
        <ChevronDown className={`size-5 text-muted transition-transform duration-150 ${open ? "rotate-180" : ""}`} aria-hidden />
      </summary>
      <div className="space-y-5 px-5 pb-5">
        <div>
          <div className="mb-2 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
            <h3 className="text-body font-semibold text-ink">Vendor and model calls</h3>
            <button type="button" onClick={() => openJourney("email")} className="min-h-6 text-small font-semibold text-primary hover:underline">
              {kind === "job_seeker" ? "How the address was found" : "How the email was found"}
            </button>
          </div>
          {journey.isPending ? (
            <Block className="h-24" />
          ) : journey.isError ? (
            <ErrorState title="We couldn't load the calls" onRetry={() => void journey.refetch()} />
          ) : calls.length === 0 ? (
            <p className="text-small text-muted">No calls yet.</p>
          ) : (
            <div className="relative overflow-x-auto rounded-lg border border-line">
              <table className="w-full min-w-[44rem] text-left text-body">
                <thead className="bg-surface-2 text-small text-ink-2">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-semibold">When</th>
                    <th scope="col" className="px-3 py-2 font-semibold">Step</th>
                    <th scope="col" className="px-3 py-2 font-semibold">{kind === "job_seeker" ? "Service" : "Vendor"}</th>
                    <th scope="col" className="px-3 py-2 font-semibold">What it asked</th>
                    <th scope="col" className="px-3 py-2 font-semibold">Result</th>
                    <th scope="col" className="px-3 py-2 text-right font-semibold">Credits</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {calls.map((c, i) => {
                    const result = resultOf(c);
                    return (
                      <tr key={i}>
                        <td className="px-3 py-2.5 whitespace-nowrap text-ink-2">{moment(c.at)}</td>
                        <td className="px-3 py-2.5 font-semibold text-ink">{c.step}</td>
                        <td className="px-3 py-2.5 text-ink-2">{serviceName(c.provider)}</td>
                        <td className="px-3 py-2.5 text-ink-2">{c.asked?.trim() || "Not recorded"}</td>
                        <td className={`px-3 py-2.5 ${resultTone(c, result)}`}>{result}</td>
                        <td className="tnum px-3 py-2.5 text-right text-ink">{credits(c.credits_milli, false)}</td>
                      </tr>
                    );
                  })}
                </tbody>
                <tfoot className="border-t border-line bg-surface-2">
                  <tr>
                    <th scope="row" colSpan={5} className="px-3 py-2 text-left text-small font-semibold text-ink-2">
                      {calls.length} {calls.length === 1 ? "call" : "calls"} in all
                    </th>
                    <td className="tnum px-3 py-2 text-right font-semibold text-ink">{credits(total, false)}</td>
                  </tr>
                </tfoot>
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
                        {m.edit_distance != null && m.edit_distance > 0 && <span className="text-small text-muted">edited {Math.round(m.edit_distance * 100)}%</span>}
                        {m.sent_at && <span className="text-small text-muted">sent {ago(m.sent_at)}</span>}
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
                <li key={i} className="relative">
                  <span aria-hidden className={`absolute top-2 -left-[21px] size-2.5 rounded-full ${DOT[l.tone]}`} />
                  <div className="text-body text-ink">
                    {l.text}
                    {l.count > 1 && <span className="text-muted"> ×{l.count}</span>}
                    {l.by && <span className="text-muted"> · by {l.by}</span>}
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
