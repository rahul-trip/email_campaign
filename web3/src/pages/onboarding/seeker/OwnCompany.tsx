/**
 * Step 5: a company the person already has in mind, added from one field without leaving setup.
 * Same call as Add companies (`POST /api/targets`), then the work starts the way "Start now" starts
 * it there; the companies they added are listed with where each one is.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Building2 } from "lucide-react";
import { useId, useState, type FormEvent } from "react";
import { client, ok } from "../../../api/client";
import { describe, leadStatus } from "../../../lib/status";
import { Button, Chip, Input, Problem } from "../../../ui/core";

/** Still being worked on: the list is read again until each one has settled. */
const WORKING = new Set(["new", "researched", "qualified", "contacts_found", "email_ready"]);

const ROW: Record<string, string> = {
  needs_confirmation: "We could not tell which company this is. Check it under Needs attention.",
  rejected: "Not added",
};

export function OwnCompany() {
  const queryClient = useQueryClient();
  const id = useId();
  const [site, setSite] = useState("");
  const mine = useQuery({
    queryKey: ["companies", "own-in-setup"],
    queryFn: () => ok(client.GET("/api/companies", { params: { query: { source: "manual", sort: "newest", limit: 5 } } })),
    refetchInterval: (query) => (query.state.data?.items.some((c) => WORKING.has(c.status)) ? 4000 : false),
  });
  const add = useMutation({
    mutationFn: async (website: string) => {
      const report = await ok(client.POST("/api/targets", { body: { website } }));
      const row = report.rows[0];
      if (row && (row.status === "accepted" || row.status === "merged" || row.status === "pending")) {
        // The work starts now, unless a run is already working: it, or the next one, picks this up.
        const runs = await ok(client.GET("/api/runs"));
        if (!runs.some((r) => r.status === "queued" || r.status === "running")) await ok(client.POST("/api/runs", { body: { mode: "manual" } }));
      }
      return report;
    },
    onSuccess: (report) => {
      const row = report.rows[0];
      if (!row || !ROW[row.status]) setSite("");
      for (const key of ["companies", "runs", "setup", "status"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
  const row = add.data?.rows[0];
  const refused = !row || !ROW[row.status] ? null : row.status === "rejected" ? `${ROW.rejected}${row.reason ? `: ${row.reason.replace(/\.$/, "")}` : ""}.` : ROW[row.status];
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (site.trim() && !add.isPending) add.mutate(site.trim());
  };
  const items = mine.data?.items ?? [];
  return (
    <section aria-labelledby={`${id}-title`} className="card space-y-3 p-4">
      <div className="flex items-center gap-3">
        <Building2 className="size-5 shrink-0 text-primary" aria-hidden />
        <h2 id={`${id}-title`} className="min-w-0 flex-1 text-heading font-semibold text-ink">
          Your own companies
        </h2>
        <Link to="/targets" className="text-small font-semibold text-primary hover:underline pointer-coarse:py-3">
          Add several at once
        </Link>
      </div>
      <form onSubmit={submit} className="space-y-1">
        <label htmlFor={`${id}-site`} className="text-small font-semibold text-ink">
          A company you already have in mind (website)
        </label>
        <div className="flex gap-2">
          <Input
            id={`${id}-site`}
            value={site}
            maxLength={300}
            inputMode="url"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            placeholder="e.g. acme.com"
            aria-describedby={refused ? `${id}-why` : `${id}-about`}
            aria-invalid={refused ? true : undefined}
            onChange={(event) => setSite(event.target.value)}
            className="min-w-0 flex-1"
          />
          <Button type="submit" variant="secondary" busy={add.isPending} disabled={!site.trim()}>
            Add
          </Button>
        </div>
        {refused ? (
          <p id={`${id}-why`} role="alert" className="text-small text-error">
            {refused}
          </p>
        ) : (
          <p id={`${id}-about`} className="max-w-[68ch] text-small text-muted">
            We research it and find who to write to, as we do for a company the search finds.
          </p>
        )}
        <Problem error={add.error} />
      </form>
      {items.length > 0 && (
        <ul aria-label="Companies you added" className="divide-y divide-line border-t border-line">
          {items.map((c) => {
            const status = describe(leadStatus, c.status, "job_seeker");
            return (
              <li key={c.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2">
                <div className="min-w-0 flex-1 basis-48">
                  <p className="truncate text-body font-semibold text-ink">{c.name || c.domain}</p>
                  {c.name && <p className="truncate text-small text-muted">{c.domain}</p>}
                </div>
                <Chip tone={status.family} dot pulse={WORKING.has(c.status)}>
                  {status.label}
                </Chip>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
