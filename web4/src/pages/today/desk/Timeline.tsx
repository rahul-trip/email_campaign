import { Link } from "@tanstack/react-router";
import { Block, ErrorState } from "../../../ui/core";
import { clockOrDay } from "../../finding/runs-ui";
import { useFeed } from "./api";
import { useWorking } from "./Dateline";

const LINK = "font-medium text-primary underline underline-offset-2 hover:text-primary-hover";

/** What I did: the newest things done for the person's companies, with a spine and square nodes. Why opens the company's journey; Fix it opens the company where retry or edit lives. */
export function Timeline() {
  const feed = useFeed(6);
  const w = useWorking();
  const now = w.kind === "working";
  return (
    <section aria-labelledby="desk-did" data-testid="desk-did">
      <h2 id="desk-did" className="mb-3 text-label font-semibold tracking-wide text-muted uppercase">
        What I did
      </h2>
      {feed.isError && !feed.data ? (
        <ErrorState title="We couldn't load the activity" onRetry={() => void feed.refetch()} />
      ) : !feed.data ? (
        <Block className="h-32" />
      ) : feed.data.length === 0 && !now ? (
        <p className="text-body text-ink-2">Nothing yet. What I do for your companies is listed here as it happens.</p>
      ) : (
        <ol className="relative space-y-4 before:absolute before:top-2 before:bottom-2 before:left-[5px] before:w-px before:bg-line-strong before:content-['']">
          {now && (
            <li className="relative grid grid-cols-[4.75rem_minmax(0,1fr)] gap-x-3 pl-5">
              <span aria-hidden className="absolute top-[7px] left-0 size-[11px] bg-primary" />
              <span className="text-small font-semibold text-working">Now</span>
              <span className="text-body text-ink">{w.text}</span>
            </li>
          )}
          {feed.data.map((line, i) => (
            <li key={`${line.at}-${i}`} className="relative grid grid-cols-[4.75rem_minmax(0,1fr)] gap-x-3 pl-5">
              <span aria-hidden className={`absolute top-[7px] left-0 size-[11px] ${line.fix ? "bg-attention-dot" : "bg-line-strong"}`} />
              <time dateTime={line.at} className="tnum text-small text-muted">
                {clockOrDay(line.at)}
              </time>
              <span className="min-w-0 text-body text-ink">
                {line.action}
                <span className="block text-small text-muted">{line.company_name}</span>
                <span className="mt-0.5 flex flex-wrap gap-x-3">
                  <Link to="/leads/$companyId" params={{ companyId: line.company_id }} hash="journey" className={LINK}>
                    Why
                  </Link>
                  {line.fix && (
                    <Link to="/leads/$companyId" params={{ companyId: line.company_id }} className={LINK}>
                      Fix it
                    </Link>
                  )}
                </span>
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
