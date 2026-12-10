/** Records whose saved plan's date has come (ADR 0041). Nothing due means no card. */
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { CalendarClock } from "lucide-react";
import { client, ok } from "../../api/client";
import { useCurrent } from "../../app/session";
import { shortDay } from "../../lib/format";
import { planChoice } from "../../lib/plan";
import { useMode } from "../../mode/ModeContext";
import { ErrorState } from "../../ui/core";
import { LeadIcon } from "../../ui/LeadIcon";
import { LINK, Panel, Rows } from "./parts";
import { poll } from "../../lib/poll";

const SHOWN = 5;
const isToday = (iso: string) =>
  new Date(iso).toDateString() === new Date().toDateString();

export function PlansDue() {
  const { words } = useMode();
  const { workspace } = useCurrent();
  const due = useQuery({
    queryKey: ["companies", "plans-due", SHOWN],
    queryFn: () =>
      ok(
        client.GET("/api/companies", {
          params: { query: { plan_due: true, sort: "updated", limit: SHOWN } },
        }),
      ),
    placeholderData: keepPreviousData,
    ...poll.lists,
  });
  const total = due.data?.total ?? 0;
  if (due.data && total === 0) return null;
  return (
    <Panel
      id="plans-due"
      title="Plans due"
      aside={
        total > 0 && (
          <span className="tnum rounded-full bg-surface-3 px-2.5 py-0.5 text-label font-semibold text-ink-2">
            {total} due
          </span>
        )
      }
    >
      {due.isError && !due.data ? (
        <ErrorState onRetry={() => void due.refetch()} />
      ) : !due.data ? (
        <Rows n={2} label="Loading plans" />
      ) : (
        <>
          <ul className="divide-y divide-line">
            {due.data.items.map((row) => {
              const name = row.name ?? row.domain;
              const until = row.plan?.until;
              return (
                <li key={row.id} className="flex items-center gap-3 py-2.5">
                  <LeadIcon domain={row.domain} name={name} />
                  <div className="min-w-0 flex-1">
                    <p className="text-body break-words text-ink-2">
                      <span className="font-semibold text-ink">{name}</span>
                      {row.plan && (
                        <>
                          {" "}
                          —{" "}
                          {row.plan.note ||
                            planChoice(row.plan.choice, workspace.kind)}
                        </>
                      )}
                    </p>
                    {until &&
                      (isToday(until) ? (
                        <span className="mt-1 inline-flex min-h-6 items-center gap-1 rounded-full bg-attention-soft px-2.5 text-label font-semibold text-attention">
                          <CalendarClock className="size-3.5" aria-hidden />
                          Due today
                        </span>
                      ) : (
                        <p className="text-small text-muted">
                          due {shortDay(until)}
                        </p>
                      ))}
                  </div>
                  <Link
                    to="/leads/$companyId"
                    params={{ companyId: row.id }}
                    className={LINK}
                    aria-label={`Open ${name}`}
                  >
                    Open
                  </Link>
                </li>
              );
            })}
          </ul>
          <p className="mt-2 text-small text-muted">
            Your team's notes on these {words.records.toLowerCase()}. The engine
            works the same whatever they say.
          </p>
          <div className="mt-3 border-t border-line pt-3">
            <Link to="/leads" search={{ plan: "due" }} className={LINK}>
              {total > SHOWN ? `See all ${total} plans` : "See all plans"}
            </Link>
          </div>
        </>
      )}
    </Panel>
  );
}
