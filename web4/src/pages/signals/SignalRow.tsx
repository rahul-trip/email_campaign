import { Link } from "@tanstack/react-router";
import { ExternalLink } from "lucide-react";
import type { components } from "../../api/schema";
import { shortDay } from "../../lib/format";
import { CompanyPeople } from "../../ui/Connections";
import { LeadIcon } from "../../ui/LeadIcon";

export type Signal = components["schemas"]["SignalOut"];

export const KIND_LABEL: Record<Signal["kind"], string> = { news: "News", trigger: "Trigger", hiring: "Hiring", tech: "Tech", hook: "Hook" };

/** One buying signal: the company, what kind it is, the headline (opens the account), one line of detail, the day, the source and the people there with what was written to each. */
export function SignalRow({ signal }: { signal: Signal }) {
  const day = signal.date ? shortDay(signal.date) : "";
  return (
    <li className="flex flex-col gap-1 px-5 py-4 sm:px-6">
      <div className="flex min-w-0 items-start gap-3">
        <LeadIcon domain={signal.domain} name={signal.company_name} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
            <Link to="/leads/$companyId" params={{ companyId: signal.company_id }} className="text-body text-ink-2 hover:text-ink hover:underline">
              {signal.company_name}
            </Link>
            <span className="inline-flex min-h-6 items-center self-center rounded-full bg-primary-soft px-2.5 text-label font-semibold whitespace-nowrap text-primary-on-soft">{KIND_LABEL[signal.kind]}</span>
            <span className="tnum text-small text-muted">{day || "undated"}</span>
          </div>
          <Link to="/leads/$companyId" params={{ companyId: signal.company_id }} className="mt-0.5 block text-title font-semibold text-ink hover:underline">
            {signal.headline}
          </Link>
          {signal.detail && <p className="mt-0.5 line-clamp-1 text-small text-ink-2">{signal.detail}</p>}
          {signal.url && (
            <a href={signal.url} target="_blank" rel="noreferrer" className="mt-1 inline-flex min-h-6 items-center gap-1 text-small font-semibold text-primary-on-soft hover:underline">
              Source <ExternalLink className="size-3.5" aria-hidden />
              <span className="sr-only">(opens in a new tab)</span>
            </a>
          )}
          <CompanyPeople companyId={signal.company_id} companyName={signal.company_name} />
        </div>
      </div>
    </li>
  );
}
