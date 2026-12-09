import { Flag, Flame } from "lucide-react";
import { emailKind, type ReviewItem } from "../../lib/cards";
import { cx } from "../../lib/cx";
import { ago } from "../../lib/format";
import { useMode } from "../../mode/ModeContext";
import { StatusBadge } from "../../ui/badges";
import { Block } from "../../ui/core";
import { Select } from "../../ui/form";
import { QuickChips } from "../../ui/FilterMenu";
import { FilterPill } from "../../ui/nav";
import { LeadIcon } from "../../ui/LeadIcon";

export const emailOf = (item: ReviewItem) =>
  item.contact.emails.find((e) => e.is_primary) ?? item.contact.emails[0];

const WORD = {
  verified: "Verified",
  fail: "Invalid",
  check: "Needs check",
  unknown: "No address",
  pass: "Pass",
  working: "Working",
} as const;

/** The email's state as a badge: icon and word. */
export function EmailBadge({ item }: { item: ReviewItem }) {
  const email = emailOf(item);
  const kind = emailKind(email?.status, email?.verification_skipped);
  return (
    <StatusBadge
      kind={kind}
      label={email?.verification_skipped ? "Not verified" : WORD[kind]}
    />
  );
}

export type Sort = "fit" | "oldest" | "newest";
/** `?only=`: what the queue is narrowed to, kept in the link. Counted on the whole queue. */
export type Only = "flagged" | "hot";
export const ONLY: readonly Only[] = ["flagged", "hot"];
export const matchesOnly = (item: ReviewItem, only: Only | undefined) =>
  only === undefined || (only === "flagged" ? item.flagged : item.company.hot);

/** Today's reviewed count, as GET /api/reports/daily gives it, with its loading and failed states. */
export type Reviewed = {
  count: number | undefined;
  pending: boolean;
  error: boolean;
  retry: () => void;
};

/** "N reviewed today": a placeholder while it loads, a quiet Try again when it failed. */
export function ReviewedToday({ reviewed }: { reviewed: Reviewed }) {
  if (reviewed.pending) return <Block className="h-4 w-28" />;
  if (reviewed.error)
    return (
      <span className="text-label text-muted">
        Today&rsquo;s count did not load ·{" "}
        <button
          type="button"
          onClick={reviewed.retry}
          className="rounded font-semibold text-primary hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
        >
          Try again
        </button>
      </span>
    );
  return (
    <span className="tnum text-label text-muted">
      {reviewed.count ?? 0} reviewed today
    </span>
  );
}
const SORTS: { value: Sort; label: string }[] = [
  { value: "fit", label: "Best fit first" },
  { value: "oldest", label: "Oldest first" },
  { value: "newest", label: "Newest first" },
];

/** The left column: one card holding every draft waiting, best fit first, one button per row. */
export function Queue({
  items,
  current,
  skipped,
  onPick,
  sort,
  onSort,
  reviewed,
  all,
  only,
  onOnly,
}: {
  all: ReviewItem[];
  only: Only | undefined;
  onOnly: (o: Only | undefined) => void;
  items: ReviewItem[];
  current: string | undefined;
  skipped: Set<string>;
  onPick: (id: string) => void;
  sort: Sort;
  onSort: (s: Sort) => void;
  reviewed: Reviewed;
}) {
  const { mode, words } = useMode();
  const job = mode === "job";
  return (
    <nav
      aria-label={`${words.messages} to approve`}
      className="overflow-hidden rounded-card border border-line bg-surface"
    >
      <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
        <div className="min-w-0">
          <h2 className="text-body font-semibold text-ink">
            {items.length}{" "}
            {items.length === 1
              ? words.message.toLowerCase()
              : words.messages.toLowerCase()}{" "}
            to approve
          </h2>
          <ReviewedToday reviewed={reviewed} />
        </div>
        <Select
          aria-label="Sort"
          value={sort}
          onChange={(e) => onSort(e.target.value as Sort)}
          className="!min-h-9 !w-auto text-small"
        >
          {SORTS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </Select>
      </div>
      <QuickChips
        label="Narrow the queue"
        className="border-b border-line px-4 py-2"
      >
        {ONLY.map((o) => {
          const n = all.filter((i) => matchesOnly(i, o)).length;
          return (
            <FilterPill
              key={o}
              label={o === "flagged" ? "Flagged" : "Hot"}
              count={n}
              selected={only === o}
              onToggle={() => onOnly(only === o ? undefined : o)}
            />
          );
        })}
      </QuickChips>
      <ul className="divide-y divide-line">
        {items.map((item) => {
          const active = item.message.id === current;
          const name = item.company.name ?? item.company.domain;
          const score = item.company.fit_score ?? "—";
          return (
            <li key={item.message.id}>
              <button
                type="button"
                onClick={() => onPick(item.message.id)}
                aria-current={active ? "true" : undefined}
                className={cx(
                  "flex min-h-11 w-full items-start gap-3 border-l-4 px-4 py-3 text-left transition-colors duration-150 active:bg-surface-3",
                  active
                    ? "border-primary bg-surface-2"
                    : "border-transparent hover:bg-surface-2",
                )}
              >
                <LeadIcon domain={item.company.domain} name={name} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1.5 text-body font-semibold text-ink">
                    {item.company.hot && (
                      <Flame
                        className="size-3.5 shrink-0 text-attention-dot"
                        aria-label="Hot"
                      />
                    )}
                    <span className="truncate">{name}</span>
                  </div>
                  <div className="truncate text-small text-ink-2">
                    {job
                      ? (item.best_role?.title ??
                        item.contact.title ??
                        words.contact)
                      : (item.contact.title ?? words.contact)}
                  </div>
                  <div
                    className={cx(
                      "mt-1 flex items-center justify-between gap-2 text-label text-muted",
                      !job && "hidden",
                    )}
                  >
                    <span className="truncate font-semibold text-ink-2">
                      {item.contact.full_name ?? words.contact}
                      {item.contact.title && `, ${item.contact.title}`}
                    </span>
                    {item.message.created_at && (
                      <span className="shrink-0">
                        Drafted {ago(item.message.created_at)}
                      </span>
                    )}
                  </div>
                  {!job &&
                    (item.message.created_at ||
                      skipped.has(item.message.id)) && (
                      <div className="mt-0.5 text-label text-muted">
                        {item.message.created_at && (
                          <>Drafted {ago(item.message.created_at)}</>
                        )}
                        {skipped.has(item.message.id) && (
                          <span className="ml-2 font-semibold">
                            Skipped for now
                          </span>
                        )}
                      </div>
                    )}
                  {job && skipped.has(item.message.id) && (
                    <div className="text-label font-semibold text-muted">
                      Skipped for now
                    </div>
                  )}
                  {item.flagged && (
                    <div className="mt-1 inline-flex items-center gap-1 text-label font-semibold text-attention">
                      <Flag className="size-3" aria-hidden /> Flagged
                    </div>
                  )}
                </div>
                <div
                  className="flex shrink-0 flex-col items-end gap-1.5"
                  title={words.score}
                >
                  <span
                    className={cx(
                      "tnum rounded-lg px-2 text-body font-semibold",
                      job && active
                        ? "bg-accent-mode-soft text-ink"
                        : "text-ink",
                      job && !active && "bg-surface-3",
                    )}
                  >
                    {score}
                  </span>
                  {!job && <EmailBadge item={item} />}
                </div>
              </button>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

export function QueueSkeleton() {
  return (
    <div
      className="grid gap-4 lg:grid-cols-[minmax(18rem,4fr)_minmax(0,8fr)]"
      aria-busy="true"
      aria-label="Loading"
    >
      <div className="space-y-2">
        {[0, 1, 2, 3, 4].map((i) => (
          <Block key={i} className="h-20" />
        ))}
      </div>
      <div className="space-y-3">
        <Block className="h-20" />
        <Block className="h-40" />
        <Block className="h-72" />
        <Block className="h-12" />
      </div>
    </div>
  );
}
