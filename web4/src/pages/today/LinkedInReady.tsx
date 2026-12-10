/**
 * LinkedIn messages waiting to be pasted by hand (written whether or not an email was confirmed).
 * Both kinds of workspace count companies. None waiting means no strip.
 */
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { client, ok } from "../../api/client";
import { count } from "../../mode/dictionary";
import { useMode } from "../../mode/ModeContext";
import { Block, Card, ErrorState } from "../../ui/core";
import { LeadIcon } from "../../ui/LeadIcon";
import { groupByCompany, PAGE } from "../linkedin/data";
import { LINK } from "./parts";
import { poll } from "../../lib/poll";

const NAMED = 3;
const CHIP =
  "inline-flex min-h-8 max-w-full items-center rounded-full bg-surface-3 px-3 text-small font-semibold text-ink-2";

export function LinkedInReady() {
  const { words } = useMode();
  const drafts = useQuery({
    queryKey: ["linkedin", "today"],
    queryFn: () =>
      ok(
        client.GET("/api/linkedin", {
          params: { query: { state: "drafted", sort: "fit", limit: PAGE } },
        }),
      ),
    ...poll.lists,
  });
  if (drafts.isError && !drafts.data)
    return (
      <ErrorState
        title="We couldn't load LinkedIn messages"
        onRetry={() => void drafts.refetch()}
      />
    );
  if (!drafts.data) return <Block className="h-24" />;
  const { items, total } = drafts.data;
  if (total === 0) return null;

  const groups = groupByCompany(items);
  // The server counts messages, not companies: past one page the count is only a floor.
  const more = total > items.length;
  const companies = more
    ? `${groups.length}+ ${words.records.toLowerCase()}`
    : count(
        groups.length,
        words.record.toLowerCase(),
        words.records.toLowerCase(),
      );
  return (
    <Card
      as="section"
      className="p-5 sm:p-6"
      aria-labelledby="linkedin-ready"
    >
      <h2 id="linkedin-ready" className="text-heading font-semibold text-ink">
        {companies} {groups.length === 1 && !more ? "has" : "have"} a LinkedIn
        message ready
      </h2>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {groups.slice(0, NAMED).map((g) => (
          <Link
            key={g.id}
            to="/linkedin"
            search={{ company: g.id }}
            className={`${CHIP} gap-2 !pl-1 hover:text-ink hover:underline`}
          >
            <LeadIcon
              domain={g.rows[0].domain}
              name={g.rows[0].company_name}
              className="!size-6 !rounded-full"
            />
            <span className="truncate">
              {g.rows[0].company_name ?? g.rows[0].domain}
            </span>
          </Link>
        ))}
        {groups.length > NAMED && (
          <span className="tnum text-small text-muted">
            +{groups.length - NAMED}
            {more ? " or more" : ""}
          </span>
        )}
      </div>
      <Link to="/linkedin" className={`${LINK} mt-2`}>
        Open LinkedIn messages
      </Link>
    </Card>
  );
}
