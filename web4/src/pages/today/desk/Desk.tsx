/**
 * Your desk, Job Search: a letter about what happened while away, the one card of what waits on the
 * person, what was done, and a small aside (profile, how much I do alone, this week). Every figure
 * is counted from the history; nothing here sends anything.
 */
import { Block, ErrorState } from "../../../ui/core";
import { CommandLine } from "./CommandLine";
import { Dateline } from "./Dateline";
import { Letter } from "./Letter";
import { ProfileNode } from "./ProfileNode";
import { Ruler } from "./Ruler";
import { ThisWeek } from "./ThisWeek";
import { Timeline } from "./Timeline";
import { WaitingCard } from "./WaitingCard";
import { useLastSeen, type ReviewItem } from "./api";

export function Desk({ items, error, retry }: { items: ReviewItem[] | undefined; error: boolean; retry: () => void }) {
  const since = useLastSeen();
  return (
    <div data-testid="desk" data-tour="today-desk" className="grid grid-cols-1 gap-x-10 gap-y-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <div className="min-w-0 space-y-8">
        <header className="space-y-4">
          <Dateline />
          <Letter since={since} />
        </header>
        <section aria-labelledby="desk-waiting-title">
          <h2 id="desk-waiting-title" className="mb-3 text-label font-semibold tracking-wide text-muted uppercase">
            Waiting on you
          </h2>
          {error && !items ? <ErrorState onRetry={retry} /> : !items ? <Block className="h-56" /> : <WaitingCard items={items} />}
        </section>
        <Timeline />
      </div>
      <aside aria-label="About you and this week" className="min-w-0 space-y-8 lg:pt-8">
        <ProfileNode />
        <Ruler />
        <ThisWeek />
        <CommandLine />
      </aside>
    </div>
  );
}
