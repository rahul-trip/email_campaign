/**
 * LinkedIn messages waiting to be pasted by hand (written whether or not an email was confirmed).
 * Customer Search counts people, Job Search companies. None waiting means no strip.
 */
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { client, ok } from "../../api/client";
import { count } from "../../mode/dictionary";
import { useMode } from "../../mode/ModeContext";
import { Block, buttonClass, Card, ErrorState } from "../../ui/core";
import { groupByCompany, PAGE } from "../linkedin/data";
import { LINK } from "./parts";

const NAMED = 3;
const CHIP =
  "inline-flex min-h-8 max-w-full items-center rounded-full bg-surface-3 px-3 text-small font-semibold text-ink-2";

const initials = (text: string) =>
  text
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]!.toUpperCase())
    .join("");

export function LinkedInReady() {
  const { mode, words } = useMode();
  const drafts = useQuery({
    queryKey: ["linkedin", "today"],
    queryFn: () =>
      ok(
        client.GET("/api/linkedin", {
          params: { query: { state: "drafted", sort: "fit", limit: PAGE } },
        }),
      ),
    refetchInterval: 30_000,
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

  if (mode === "job") {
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
              className={`${CHIP} hover:text-ink hover:underline`}
            >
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

  // One message per person, so the count of messages is the count of people.
  const shown = items.slice(0, NAMED);
  return (
    <Card
      as="section"
      className="flex flex-wrap items-center gap-x-4 gap-y-3 p-5 sm:p-6"
      aria-labelledby="linkedin-ready"
    >
      <div aria-hidden className="flex shrink-0 -space-x-2">
        {shown.map((row) => (
          <span
            key={row.item.id}
            className="flex size-9 items-center justify-center rounded-full border-2 border-surface bg-surface-3 text-label font-semibold text-ink-2"
          >
            {initials(row.person ?? row.company_name ?? row.domain)}
          </span>
        ))}
        {total > NAMED && (
          <span className="tnum flex size-9 items-center justify-center rounded-full border-2 border-surface bg-surface-3 text-label font-semibold text-ink-2">
            +{total - NAMED}
          </span>
        )}
      </div>
      <h2
        id="linkedin-ready"
        className="min-w-0 flex-1 basis-48 text-body font-semibold text-ink"
      >
        {count(total, "person", "people")} {total === 1 ? "is" : "are"} ready
        for a LinkedIn message
      </h2>
      <Link to="/linkedin" className={buttonClass("secondary")}>
        Open LinkedIn messages
      </Link>
    </Card>
  );
}
