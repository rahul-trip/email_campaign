/**
 * A company's open roles, for a job seeker: read by research from its own job board or careers
 * page, matches first. Whether nothing was read, the board was empty or it failed are three
 * different things, and each says so.
 */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Briefcase, CircleCheck, ExternalLink, RefreshCw } from "lucide-react";
import { useId, useState, type ReactNode } from "react";
import { client, ok, type Schemas } from "../api/client";
import { shortDay } from "../lib/format";
import { Button, buttonClass, Chip } from "../ui/core";

type Role = { title: string; place: string; remote: "yes" | "no" | "unknown"; team: string; published: string; url: string; source: "board" | "page"; match: boolean };
type Company = Schemas["CompanyOut"];

const SHOWN = 3;

export const matchingRoles = (n: number) => `${n} matching ${n === 1 ? "role" : "roles"}`;

/** A role's title, linked when its own address is known. It opens beside the app. */
export function RoleLink({ title, url }: { title: string; url: string }) {
  if (!url) return <span className="font-medium text-ink [overflow-wrap:anywhere]">{title}</span>;
  return (
    <a href={url} target="_blank" rel="noopener noreferrer" className="font-medium text-ink [overflow-wrap:anywhere] underline decoration-line-strong underline-offset-4 hover:text-primary hover:decoration-primary">
      {title} <ExternalLink className="mb-0.5 inline size-3.5 text-muted" aria-hidden />
      <span className="sr-only"> (opens in a new tab)</span>
    </a>
  );
}

/** A company's jobs page on Y Combinator ("Work at a Startup"). Only linked: YC's terms forbid
 * reading it for the person, so they open it themselves. */
export function YcJobsLink({ url, company }: { url: string; company: string }) {
  return (
    <a href={url} target="_blank" rel="noopener noreferrer" className={buttonClass("secondary", "sm")}>
      Open on Work at a Startup <ExternalLink className="size-3.5" aria-hidden />
      <span className="sr-only"> ({company}'s roles, opens in a new tab)</span>
    </a>
  );
}

/** Where, how and when: "Berlin · On site · 28 Nov". */
export function about(role: Pick<Role, "place" | "remote" | "published">): string {
  const remote = role.remote === "yes" ? (/remote/i.test(role.place) ? "" : "Remote") : role.remote === "no" ? "On site" : "";
  return [role.place, remote, role.published && shortDay(role.published)].filter(Boolean).join(" · ");
}

export function OpenRoles({ company, readOnly, ycJobsUrl }: { company: Company; readOnly: boolean; ycJobsUrl?: string | null }) {
  const queryClient = useQueryClient();
  const id = useId();
  const [all, setAll] = useState(false);
  const research = (company.research ?? {}) as { open_roles?: Role[]; open_roles_read_at?: string; open_roles_board?: unknown };
  const roles = research.open_roles;
  const board = Boolean(research.open_roles_board);
  const check = useMutation({
    mutationFn: () => ok(client.POST("/api/companies/{company_id}/open-roles", { params: { path: { company_id: company.id } } })),
    onSuccess: () => {
      for (const key of ["lead", "companies", "review"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
  const matches = roles?.filter((r) => r.match).length ?? 0;
  const fromPage = roles?.[0]?.source === "page";
  let line: ReactNode = null;
  if (!roles) line = board ? "Their job board could not be read last time." : "Not read yet. Research reads them when it finds a job board or a careers page.";
  else if (!roles.length) line = "None open right now.";
  else if (!matches) line = `${roles.length} open, none in your line of work.`;

  return (
    <section aria-labelledby={id} data-testid="open-roles" className="card min-w-0 p-4">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <h2 id={id} className="text-heading font-semibold text-ink">
          Open roles
        </h2>
        {matches > 0 && <Chip tone="good">{matches} {matches === 1 ? "matches" : "match"} you</Chip>}
        <div className="ml-auto flex items-center gap-1">
          {roles && research.open_roles_read_at && <span className="text-small text-muted">Checked {shortDay(research.open_roles_read_at)}</span>}
          {board && !readOnly && (
            <Button variant="ghost" size="sm" className="-mr-2" busy={check.isPending} onClick={() => check.mutate()}>
              {!check.isPending && <RefreshCw className="size-3.5" aria-hidden />} {check.isPending ? "Checking…" : "Check again"}
            </Button>
          )}
        </div>
      </div>
      {/* Not the shared error box: it would tell the person to reload, which does not help here. */}
      {check.error && (
        <p role="alert" className="mt-1 text-small font-medium text-attention">
          {check.error.message}
        </p>
      )}
      {line && !(check.error && !roles) && <p className="mt-1 text-body text-muted">{line}</p>}
      {roles && roles.length > 0 && (
        <ul id={`${id}-list`} className="mt-2 divide-y divide-line border-t border-line">
          {(all ? roles : roles.slice(0, SHOWN)).map((role) => (
            <li key={role.title + role.place} className="flex gap-2.5 py-2">
              {matches > 0 && <span className="w-4 shrink-0 pt-1">{role.match && <CircleCheck className="size-4 text-good" role="img" aria-label="Matches you:" />}</span>}
              <div className="min-w-0 text-body">
                <RoleLink title={role.title} url={role.url} />
                {about(role) && <p className="text-small text-muted">{about(role)}</p>}
              </div>
            </li>
          ))}
        </ul>
      )}
      {ycJobsUrl && (
        <div data-testid="yc-jobs-link" className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-2 border-t border-line pt-2">
          <p className="min-w-0 flex-1 text-small text-muted">They also list roles on Y Combinator's jobs board.</p>
          <YcJobsLink url={ycJobsUrl} company={company.name ?? company.domain} />
        </div>
      )}
      {roles && (roles.length > SHOWN || fromPage) && (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-line pt-2">
          {roles.length > SHOWN && (
            <button type="button" aria-expanded={all} aria-controls={`${id}-list`} onClick={() => setAll(!all)} className="press rounded text-small font-semibold text-primary hover:underline">
              {all ? "Show fewer" : `Show all ${roles.length}`}
            </button>
          )}
          {fromPage && <p className="text-small text-muted">Read from their careers page.</p>}
        </div>
      )}
    </section>
  );
}

/** One quiet line above a note: the open role that suits the person best. */
export function BestRole({ role }: { role: Schemas["BestRoleOut"] }) {
  return (
    <p data-testid="best-role" className="mb-3 flex items-start gap-2 text-small text-muted">
      <Briefcase className="mt-0.5 size-4 shrink-0" aria-hidden />
      <span className="min-w-0">
        Open role: <RoleLink title={role.title} url={role.url} />
        {role.place && ` · ${role.place}`}
      </span>
    </p>
  );
}
