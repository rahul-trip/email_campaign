/** The first few records waiting on a person, and the way to all of them. */
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { client, ok } from "../../api/client";
import { useCounts } from "../../lib/usage";
import { useMode } from "../../mode/ModeContext";
import { ErrorState } from "../../ui/core";
import { plainStatus } from "../records/data";
import { LINK, Panel, Rows } from "./parts";

export function NeedsYouCard() {
  const { mode, words } = useMode();
  const { needsYou } = useCounts();
  const waiting = useQuery({
    queryKey: ["companies", "needs-you", 3],
    queryFn: () =>
      ok(
        client.GET("/api/companies", {
          params: { query: { bucket: "decision", limit: 3 } },
        }),
      ),
    refetchInterval: 30_000,
  });
  return (
    <Panel
      id="needs-you"
      title={words.needsYou}
      aside={
        needsYou > 3 && (
          <span className="tnum text-small text-muted">3 of {needsYou}</span>
        )
      }
    >
      {waiting.isError && !waiting.data ? (
        <ErrorState onRetry={() => void waiting.refetch()} />
      ) : !waiting.data ? (
        <Rows label="Loading what needs you" />
      ) : waiting.data.items.length === 0 ? (
        <p className="py-3 text-body text-muted">
          Nothing is waiting for you. Everything is moving or done.
        </p>
      ) : (
        <ul>
          {waiting.data.items.map((row) => {
            const name = row.name ?? row.domain;
            return (
              <li
                key={row.id}
                className="flex min-h-11 items-center gap-3 py-1.5"
              >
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
      <div className="mt-3 border-t border-line pt-3">
        <Link to="/attention" className={LINK}>
          Open {words.needsYou}
        </Link>
      </div>
    </Panel>
  );
}
