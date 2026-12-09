import { Link } from "@tanstack/react-router";
import { isViewing, useCurrent } from "../app/session";
import { slotsFor, tallyOf, type ReviewItem } from "../lib/cards";
import { cx } from "../lib/cx";
import { useMode } from "../mode/ModeContext";
import { ScoreChip, StatusBadge } from "./badges";
import { buttonClass, Card } from "./core";

/**
 * One card for both modes: the record's name, its score, four fixed facts (so a person can triage
 * without opening anything) and what the criteria found. Only the first card on a page carries the
 * primary button.
 */
export function DecisionCard({ item, primary, to }: { item: ReviewItem; primary?: boolean; to: "/review" }) {
  const { mode, words } = useMode();
  const readOnly = isViewing(useCurrent().workspace);
  const { company, contact } = item;
  const slots = slotsFor(mode, words.slots, item);
  const t = tallyOf(company);
  const title = company.name ?? company.domain;
  return (
    <Card as="article" className="flex flex-col gap-4 p-5" aria-label={title}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="truncate text-heading font-semibold text-ink">{title}</h3>
          <p className="truncate text-small text-muted">
            {contact.full_name ? `${contact.full_name}${contact.title ? `, ${contact.title}` : ""}` : words.contact}
          </p>
        </div>
        <ScoreChip value={company.fit_score} />
      </div>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 border-y border-line py-3">
        {slots.map((slot) => (
          <div key={slot.label} className="min-w-0">
            <dt className="text-label font-semibold text-muted">{slot.label}</dt>
            <dd className={cx("mt-0.5 text-small", slot.value ? "text-ink" : "text-faint")}>
              {slot.status ? <StatusBadge kind={slot.status} label={slot.value} /> : (slot.value ?? "Not known")}
            </dd>
          </div>
        ))}
      </dl>
      {t && (
        <div className="flex flex-wrap gap-1.5" aria-label="What the criteria found">
          <StatusBadge kind="pass" label={`${t.pass} Pass`} />
          <StatusBadge kind="fail" label={`${t.fail} Fail`} />
          <StatusBadge kind="unknown" label={`${t.unknown} Unknown`} />
        </div>
      )}
      <div className="mt-auto flex items-center gap-2">
        <Link to={to} search={{ message: item.message.id }} className={buttonClass(primary ? "primary" : "secondary", "md")}>
          Review {words.message.toLowerCase()}
        </Link>
        {!readOnly && (
          <Link to={to} search={{ message: item.message.id, notafit: 1 }} title="Tell us this company isn't right; we'll stop it and learn from it." className={buttonClass("tertiary", "md")}>
            Not a fit
          </Link>
        )}
      </div>
    </Card>
  );
}
