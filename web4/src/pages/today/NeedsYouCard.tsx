/** The first few records waiting on a person, and the way to all of them. */
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { client, ok } from "../../api/client";
import { checkingQuery, useCounts } from "../../lib/usage";
import { count } from "../../mode/dictionary";
import { useMode } from "../../mode/ModeContext";
import { ErrorState } from "../../ui/core";
import { LeadIcon } from "../../ui/LeadIcon";
import { plainStatus } from "../records/data";
import { LINK, Panel, Rows } from "./parts";
import { poll } from "../../lib/poll";

export function NeedsYouCard() {
  const { mode, words } = useMode();
  const { decision, websites, credits, ready } = useCounts();
  const others = [
    { n: websites, text: count(websites, "website to confirm", "websites to confirm"), tab: "website" },
    { n: credits, text: `${credits} waiting for credits`, tab: "credits" },
  ].filter((o) => o.n > 0);
  const waiting = useQuery({
    queryKey: ["companies", "needs-you", 3],
    queryFn: () =>
      ok(
        client.GET("/api/companies", {
          params: { query: { bucket: "decision", limit: 3 } },
        }),
      ),
    ...poll.lists,
  });
  // Needs you also counts addresses still being checked (lib/usage.ts), which the "decision" bucket leaves out.
  const checking = useQuery(checkingQuery);
  const rows = waiting.data && checking.data ? [...waiting.data.items, ...checking.data.items].slice(0, 3) : undefined;
  const failed = (waiting.isError && !waiting.data) || (checking.isError && !checking.data);
  return (
    <Panel
      id="needs-you"
      title={words.needsYou}
      aside={
        decision > 3 && rows && (
          <span className="tnum text-small text-muted">3 of {decision}</span>
        )
      }
    >
      {failed ? (
        <ErrorState onRetry={() => void Promise.all([waiting.refetch(), checking.refetch()])} />
      ) : !rows || (!ready && rows.length === 0) ? (
        <Rows label="Loading what needs you" />
      ) : rows.length === 0 && others.length === 0 ? (
        <p className="py-3 text-body text-muted">
          Nothing is waiting for you. Everything is moving or done.
        </p>
      ) : (
        <ul>
          {rows.map((row) => {
            const name = row.name ?? row.domain;
            return (
              <li
                key={row.id}
                className="flex min-h-11 items-center gap-3 py-1.5"
              >
                <LeadIcon domain={row.domain} name={name} />
                <p className="min-w-0 flex-1 text-body break-words text-ink-2">
                  <span className="text-ink">{name}</span> —{" "}
                  {
                    plainStatus(row, mode === "job" ? "job_seeker" : "seller")
                      .label
                  }
                </p>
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
      )}
      {others.length > 0 && (
        <ul className="mt-1">
          {others.map((o) => (
            <li key={o.tab} className="flex min-h-11 items-center gap-3 py-1.5">
              <p className="tnum min-w-0 flex-1 text-body text-ink">{o.text}</p>
              <Link to="/attention" search={{ tab: o.tab } as never} className={LINK} aria-label={`Open ${o.text}`}>
                Open
              </Link>
            </li>
          ))}
        </ul>
      )}
      <div className="mt-3 border-t border-line pt-3">
        <Link to="/attention" className={LINK}>
          Open {words.needsYou}
        </Link>
      </div>
    </Panel>
  );
}
