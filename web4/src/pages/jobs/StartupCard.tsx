import { Link } from "@tanstack/react-router";
import { ArrowUpRight } from "lucide-react";
import type { components } from "../../api/schema";
import { Card } from "../../ui/core";
import { LeadIcon } from "../../ui/LeadIcon";

type YcJobs = components["schemas"]["YcJobsOut"];

/**
 * Companies the Y Combinator directory found list their roles on YC's own jobs board. The page is
 * linked for the person to open; it is never read (YC's terms forbid automated reading).
 */
export function StartupCard({ items }: { items: YcJobs[] }) {
  if (items.length === 0) return null;
  return (
    <Card as="section" aria-labelledby="yc-jobs" className="mt-8 overflow-hidden">
      <div className="border-b border-line px-5 py-4 sm:px-6">
        <h2 id="yc-jobs" className="text-title font-semibold text-ink">
          More roles on Work at a Startup
        </h2>
        <p className="mt-1 text-small text-ink-2">
          These companies came from the Y Combinator directory and list their roles on YC's jobs board. Open a company's page there to see them.
        </p>
      </div>
      <ul className="divide-y divide-line">
        {items.map((y) => (
          <li key={y.company_id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-5 py-3 sm:px-6">
            <span className="flex min-w-0 items-center gap-3">
              <LeadIcon domain={y.domain} name={y.company_name} />
              <Link to="/leads/$companyId" params={{ companyId: y.company_id }} className="min-w-0 text-body font-medium break-words text-ink hover:underline">
                {y.company_name}
              </Link>
            </span>
            <a href={y.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-small font-medium text-ink-2 hover:text-ink hover:underline">
              See roles on Work at a Startup <ArrowUpRight className="size-3.5" aria-hidden />
              <span className="sr-only">(opens in a new tab)</span>
            </a>
          </li>
        ))}
      </ul>
    </Card>
  );
}
