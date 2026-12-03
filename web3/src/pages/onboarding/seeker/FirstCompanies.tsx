/** Step 5: start the first search or bring a company, and watch what is found. Same search as a seller's first leads. */
import { Link } from "@tanstack/react-router";
import { Loader2, Search } from "lucide-react";
import { useCurrent } from "../../../app/session";
import { Button, buttonClass, Chip, Problem, type Tone } from "../../../ui/core";
import { useFirstSearch } from "../FirstLeads";

export type FirstSearch = ReturnType<typeof useFirstSearch>;

const VERDICT: Record<string, [string, Tone]> = {
  accepted: ["Added", "good"],
  over_limit: ["Fits, kept for the next search", "working"],
  unresolved: ["Fits, no website found yet", "attention"],
  already_lead: ["You have it already", "neutral"],
  rejected: ["Does not fit", "neutral"],
  unscreened: ["Checked again in the next search", "working"],
};

const PHASE: Record<string, string> = {
  looking: "Looking for companies.",
  screening: "Checking which ones fit you.",
  researching: "Researching the companies that fit.",
};

const companies = (n: number) => `${n} ${n === 1 ? "company" : "companies"}`;

/** Where the search is, in plain words. */
export function searchLine(f: FirstSearch): string {
  if (!f.run) return "";
  if (f.run.status === "queued") return "The search starts soon.";
  if (f.live) return `${f.run.phase ? `${PHASE[f.run.phase]} ` : ""}${companies(f.companies.length)} checked so far, ${f.added} added.`;
  if (f.run.status !== "succeeded") return "The search stopped before it finished. You can start it again.";
  const t = f.totals;
  if (t?.newLeads) return `The search added ${companies(t.newLeads)}.`;
  return t?.alreadyLeads ? "The search found only companies you already have." : "The search found no new companies that fit.";
}

/** `quiet`: something was found or is running, so the page's main button is the one that goes on. */
export function FirstCompanies({ f, quiet }: { f: FirstSearch; quiet: boolean }) {
  const { workspace } = useCurrent();
  return (
    <div className="space-y-3">
      <div className="card flex flex-wrap items-center gap-3 p-4">
        <Search className="size-5 shrink-0 text-primary" aria-hidden />
        <p className="min-w-0 flex-1 basis-56 text-body text-ink">Find up to 10 companies that fit you. Uses AI credits.</p>
        <Link to="/targets" className={buttonClass("secondary")}>
          Add my own
        </Link>
        <Button variant={quiet ? "secondary" : "primary"} busy={f.start.isPending} disabled={Boolean(f.noCredit) || Boolean(f.working)} onClick={() => f.start.mutate()}>
          {f.run && !f.live ? "Search again" : "Start search"}
        </Button>
        {f.noCredit && <p className="basis-full text-small text-muted">No search can start: no AI credits are left, or the engine is stopped.</p>}
        <Problem error={f.start.error} className="basis-full" />
      </div>
      {f.run && (
        <section aria-labelledby="search-title" className="card p-4">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h2 id="search-title" className="flex items-center gap-2 text-heading font-semibold text-ink">
              {f.live && <Loader2 className="size-4 animate-spin text-working motion-reduce:animate-none" aria-hidden />}
              {f.run.status === "queued" ? "Waiting to start" : f.live ? "Searching now" : f.run.status === "succeeded" ? "The search has finished" : "The search stopped"}
            </h2>
            <Link to="/runs/$runId" params={{ runId: f.run.id }} className="text-small font-semibold text-primary hover:underline sm:ml-auto">
              See this search
            </Link>
          </div>
          <p role="status" className="mt-1 text-body text-ink-2">
            {searchLine(f)}
          </p>
          {f.companies.length > 0 && (
            <ul aria-label={`Companies found for ${workspace.name}`} className="mt-4 divide-y divide-line border-t border-line">
              {f.companies.map((c) => {
                const [label, tone] = VERDICT[c.verdict] ?? [c.verdict, "neutral" as Tone];
                return (
                  <li key={c.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
                    <div className="min-w-0 flex-1 basis-48">
                      <p className="truncate text-body font-semibold text-ink">{c.name}</p>
                      {(c.reason || c.domain) && <p className="text-small text-muted">{c.reason || c.domain}</p>}
                    </div>
                    <Chip tone={tone}>
                      {label}
                    </Chip>
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
