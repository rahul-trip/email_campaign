/** Step 5: start the first search or bring a company, and watch what is found. Same search as a seller's first leads. */
import { Link } from "@tanstack/react-router";
import { ArrowRight, ListPlus, Loader2, Search } from "lucide-react";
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

export function FirstCompanies({ f }: { f: FirstSearch }) {
  const { workspace } = useCurrent();
  return (
    <div className="@container space-y-4">
      <div className="grid gap-4 @2xl:grid-cols-2">
        <section aria-labelledby="find-title" className="card flex flex-col items-start p-5">
          <span className="flex size-10 items-center justify-center rounded-xl bg-surface-3 text-primary">
            <Search className="size-5" aria-hidden />
          </span>
          <h2 id="find-title" className="mt-3 text-heading font-semibold text-ink">
            Find companies for me
          </h2>
          <p className="mt-1 mb-4 text-body text-muted">Outbound searches the web for companies that match your job search, and adds the ones that fit. It uses AI credits.</p>
          <Button className="mt-auto" busy={f.start.isPending} disabled={Boolean(f.noCredit) || Boolean(f.working)} onClick={() => f.start.mutate()}>
            Find up to 10 companies
          </Button>
          {f.noCredit && <p className="mt-2 text-body text-muted">A search cannot start now: there are no AI credits left, or the engine is stopped for this workspace. You can still add your own companies.</p>}
          <Problem error={f.start.error} className="mt-3 !text-body" />
        </section>
        <section aria-labelledby="own-title" className="card flex flex-col items-start p-5">
          <span className="flex size-10 items-center justify-center rounded-xl bg-surface-3 text-primary">
            <ListPlus className="size-5" aria-hidden />
          </span>
          <h2 id="own-title" className="mt-3 text-heading font-semibold text-ink">
            I have companies in mind
          </h2>
          <p className="mt-1 mb-4 text-body text-muted">Type a company's website, paste a list or upload a file.</p>
          <Link to="/targets" className={buttonClass("secondary", "md", "mt-auto")}>
            Add companies <ArrowRight className="size-4" aria-hidden />
          </Link>
        </section>
      </div>
      {f.run && (
        <section aria-labelledby="search-title" className="card p-5">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <h2 id="search-title" className="flex items-center gap-2 text-heading font-semibold text-ink">
              {f.live && <Loader2 className="size-4 animate-spin text-working motion-reduce:animate-none" aria-hidden />}
              {f.run.status === "queued" ? "Waiting to start" : f.live ? "Searching now" : f.run.status === "succeeded" ? "The search has finished" : "The search stopped"}
            </h2>
            <Link to="/runs/$runId" params={{ runId: f.run.id }} className="text-body font-semibold text-primary hover:underline sm:ml-auto">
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
                  <li key={c.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-3">
                    <div className="min-w-0 flex-1 basis-48">
                      <p className="truncate text-body font-semibold text-ink">{c.name}</p>
                      {(c.reason || c.domain) && <p className="text-body text-muted">{c.reason || c.domain}</p>}
                    </div>
                    <Chip tone={tone} className="h-auto py-1 !text-body">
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
