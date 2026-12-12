import { Link } from "@tanstack/react-router";
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "../../lib/cx";
import { useQuery } from "@tanstack/react-query";
import { client, ok } from "../../api/client";
import { credits, plainError, shortDay } from "../../lib/format";
import { planText } from "../../lib/plan";
import { useKind } from "../../lib/words";
import { countryName } from "../records/fields";
import { SOURCES } from "../records/query";
import { ScoreChip, StatusBadge } from "../../ui/badges";
import { Card } from "../../ui/core";
import { LeadIcon } from "../../ui/LeadIcon";
import type { Row } from "../records/data";

const TONE = {
  attention: "bg-attention-soft text-attention",
  working: "bg-working-soft text-working",
  neutral: "bg-surface-2 text-ink-2",
  error: "bg-error-soft text-error",
} as const;

export type PillDef = { icon: LucideIcon; label: string; tone: keyof typeof TONE };

/** An icon and a word, never only a colour. */
export const Pill = ({ icon: Icon, label, tone }: PillDef) => (
  <span className={cx("inline-flex min-h-6 items-center gap-1 rounded-full px-2.5 text-label font-semibold", TONE[tone])}>
    <Icon className="size-3.5 shrink-0" aria-hidden />
    {label}
  </span>
);

/** The quiet third action: a link-coloured text button. */
export const textButton =
  "inline-flex min-h-8 items-center rounded-lg px-2 text-left text-small font-semibold text-primary hover:bg-surface-2 disabled:cursor-not-allowed disabled:opacity-50 pointer-coarse:min-h-11";

/** One card: name and pill, why, a line of facts, the fit ring above the actions at the right, and room below. */
export function NeedCard({ company: c, pill, why, note, actions, children }: { company: Row; pill?: PillDef; why: ReactNode; note?: ReactNode; actions?: ReactNode; children?: ReactNode }) {
  const kind = useKind();
  const title = c.name ?? c.domain;
  // Shared with the other pages that read the campaigns; only the minimum fit is used here.
  const campaigns = useQuery({ queryKey: ["campaigns"], queryFn: () => ok(client.GET("/api/settings/campaigns")) });
  const minimum = campaigns.data?.find((x) => x.id === c.campaign_id)?.min_fit_score ?? null;
  const person = [c.summary?.contact_name, c.summary?.contact_title].filter(Boolean).join(", ");
  const spent = c.summary?.credits_milli ?? 0;
  const facts = [
    person || null,
    SOURCES[c.source as keyof typeof SOURCES] ?? null,
    spent ? `${credits(spent)} used so far` : null,
    c.updated_at ? `Last change ${shortDay(c.updated_at)}` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  const below = c.status === "failed" && minimum != null && c.fit_score != null && c.fit_score < minimum;
  return (
    <li>
      <Card as="article" aria-label={title} className="p-4 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-3">
          <div className="flex min-w-0 flex-1 basis-72 items-start gap-3">
            <LeadIcon domain={c.domain} name={title} />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <Link to="/leads/$companyId" params={{ companyId: c.id }} className="min-w-0 text-heading font-semibold break-words text-ink hover:text-primary">
                  {title}
                </Link>
                {pill && <Pill {...pill} />}
                {c.hot && <StatusBadge kind="check" label="Worth a look" />}
              </div>
              <p className="mt-1 text-body text-ink-2">{why}</p>
              {note && <p className="text-small text-ink-2">{note}</p>}
              <p className="text-small text-muted">
                <span className="font-mono">{c.domain}</span>
                {c.country_code && <> · {countryName(c.country_code)}</>}
                {c.plan && <> · Plan: {planText(c.plan, kind)}</>}
              </p>
              {facts && <p className="text-small text-muted">{facts}</p>}
              {below && <p className="text-small text-ink-2">Fit {c.fit_score} is below your minimum ({minimum}): probably not worth retrying.</p>}
              {(c.fit_reason || c.last_error) && (
                <details className="mt-1">
                  <summary className="min-h-8 cursor-pointer text-small font-semibold text-primary-on-soft">Details</summary>
                  <div className="mt-1 space-y-1 text-small text-ink-2">
                    {c.fit_reason && (
                      <p>
                        <span className="font-semibold">Why it fits: </span>
                        {c.fit_reason}
                      </p>
                    )}
                    {c.last_error && (
                      <p>
                        <span className="font-semibold">What went wrong: </span>
                        {plainError(c.last_error)}
                      </p>
                    )}
                  </div>
                </details>
              )}
            </div>
          </div>
          {(actions || c.fit_score != null) && (
            // The score sits above the buttons; a lead with no score shows no ring, never a 0.
            <div className="flex flex-col items-start gap-2 sm:items-end">
              {c.fit_score != null && <ScoreChip value={c.fit_score} minimum={minimum} />}
              {actions && <div className="flex flex-wrap items-center gap-2 sm:justify-end">{actions}</div>}
            </div>
          )}
        </div>
        {children}
      </Card>
    </li>
  );
}
