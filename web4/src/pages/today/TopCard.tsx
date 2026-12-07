/**
 * One of the best three drafts: who, its score, what the criteria found, and the two decisions.
 * A job seeker's card names the role. Only the first card's button is filled.
 */
import { Link } from "@tanstack/react-router";
import { isViewing, useCurrent } from "../../app/session";
import { tallyOf, type ReviewItem } from "../../lib/cards";
import { useMode } from "../../mode/ModeContext";
import { StatusBadge } from "../../ui/badges";
import { buttonClass, Card } from "../../ui/core";

export function TopCard({
  item,
  primary,
}: {
  item: ReviewItem;
  primary: boolean;
}) {
  const { mode } = useMode();
  const readOnly = isViewing(useCurrent().workspace);
  const { company, contact } = item;
  const name = company.name ?? company.domain;
  const role = item.best_role?.title;
  const score = company.fit_score;
  const t = tallyOf(company);
  const who = [contact.full_name, contact.title].filter(Boolean).join(", ");
  return (
    <Card as="article" className="flex flex-col gap-3 p-5" aria-label={name}>
      {mode === "job" ? (
        <div className="flex items-start justify-between gap-3">
          <h3 className="min-w-0 text-heading font-semibold break-words text-ink">
            {name}
            {role && ` — ${role}`}
          </h3>
          {score != null && (
            <span className="tnum inline-flex min-h-7 shrink-0 items-center rounded-full bg-surface-3 px-2.5 text-small font-semibold text-ink">
              Fit {score}
            </span>
          )}
        </div>
      ) : (
        <h3 className="text-heading font-semibold break-words text-ink">
          {name}
          {score != null && <span className="tnum"> · ICP fit {score}</span>}
        </h3>
      )}
      {who && <p className="-mt-2 truncate text-small text-muted">{who}</p>}
      {t && (
        <div
          className="flex flex-wrap gap-1.5"
          aria-label="What the criteria found"
        >
          <StatusBadge kind="pass" label={`${t.pass} Pass`} />
          {/* None failed is not a warning, so it is not red. */}
          <StatusBadge
            kind="fail"
            label={`${t.fail} Fail`}
            className={t.fail === 0 ? "bg-surface-3 text-ink-2" : undefined}
          />
          <StatusBadge kind="unknown" label={`${t.unknown} Unknown`} />
        </div>
      )}
      <div className="mt-auto flex flex-wrap items-center gap-2 pt-1">
        <Link
          to="/review"
          search={{ message: item.message.id }}
          className={buttonClass(primary ? "primary" : "secondary")}
        >
          Review {mode === "job" ? "note" : "draft"}
        </Link>
        {!readOnly && (
          <Link
            to="/review"
            search={{ message: item.message.id, notafit: 1 }}
            className={buttonClass("tertiary")}
          >
            Not a fit
          </Link>
        )}
      </div>
    </Card>
  );
}
