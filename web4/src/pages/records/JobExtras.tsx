/**
 * The Job Search parts of a company's page: its open roles, what came of it (the person's own
 * record) and their public page for this company.
 */
import { Tooltip } from "../../ui/Tooltip";
import { hint } from "../../lib/hints";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Check, Copy, EyeOff, Globe, PenLine, RefreshCw, ExternalLink } from "lucide-react";
import { useEffect, useState } from "react";
import { ApiProblem, client, ok, type Schemas } from "../../api/client";
import { moment, shortDay } from "../../lib/format";
import { outcomeLabel, outcomesFor, type OutcomeValue } from "../../lib/outcome";
import type { Mode } from "../../mode/dictionary";
import { useMode } from "../../mode/ModeContext";
import { cx } from "../../lib/cx";
import { Block, Button, buttonClass, Card } from "../../ui/core";
import { ConfirmDialog, useToast } from "../../ui/overlay";
import { useAct } from "./act";
import type { Company } from "./data";
import { RoleTitleLink, safeHttp } from "../../ui/RoleLink";

type Role = { title?: string; place?: string; remote?: "yes" | "no" | "unknown"; published?: string; url?: string; listed_on?: string; source?: "board" | "page" | "search_link"; match?: boolean };
type ResearchRoles = { open_roles?: Role[]; open_roles_read_at?: string; open_roles_board?: unknown };

const rolesOf = (company: Pick<Company, "research">) => (company.research ?? {}) as ResearchRoles;

/** The first open role that matches what the person looks for, with where it is and when it was posted (when the board says). */
export const matchedRole = (company: Pick<Company, "research">): { title: string; where: string; published: string | null } | null => {
  const r = (rolesOf(company).open_roles ?? []).find((x) => x.match && x.title);
  if (!r?.title) return null;
  const published = r.published && !Number.isNaN(Date.parse(r.published)) ? r.published : null;
  return { title: r.title, where: where(r), published };
};

/** The role a person would apply for here: the first matching open role, else none. */
export const bestRole = (company: Company): string | null => {
  const roles = rolesOf(company).open_roles ?? [];
  return (roles.find((r) => r.match) ?? null)?.title ?? null;
};

const where = (r: Role): string => {
  const remote = r.remote === "yes" ? (/remote/i.test(r.place ?? "") ? "" : "Remote") : "";
  return [r.place, remote].filter(Boolean).join(", ");
};

export function OpenRolesCard({ company, readOnly, ycJobsUrl }: { company: Company; readOnly: boolean; ycJobsUrl?: string | null }) {
  const { run, is } = useAct();
  const research = rolesOf(company);
  const roles = (research.open_roles ?? []).filter((r) => r.title);
  const read = Array.isArray(research.open_roles);
  const board = Boolean(research.open_roles_board);
  const from = roles[0]?.source === "search_link" ? "found by search" : roles[0]?.source === "page" ? "from their careers page" : "from their job board";
  const matching = roles.filter((r) => r.match).length;
  // Only what research stored: a board address, or the careers page a role was read from. Never built here.
  const boardUrl = typeof research.open_roles_board === "string" && safeHttp(research.open_roles_board) ? research.open_roles_board : null;
  const pageUrl = roles.find((r) => r.source === "page" && safeHttp(r.url))?.url ?? null;
  // Order: the role's own link, the page that listed it, then the company's board or careers page.
  const fallbackOf = (r: Role): { url: string | null; label: string } =>
    safeHttp(r.listed_on)
      ? { url: r.listed_on ?? null, label: r.source === "page" ? "Listed on their careers page" : r.source === "search_link" ? "Listed on the employer's page" : "Listed on their job board" }
      : boardUrl
        ? { url: boardUrl, label: "Listed on their job board" }
        : { url: pageUrl, label: "Listed on their careers page" };
  return (
    <Card as="section" aria-labelledby="open-roles" className="p-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 id="open-roles" className="text-title font-semibold text-ink">
            Open roles
          </h2>
          {read && research.open_roles_read_at && (
            <p className="text-small text-ink-2">
              Checked {moment(research.open_roles_read_at)} · {from}
            </p>
          )}
          {read && roles.length > 0 && (
            <p className="text-small font-semibold text-ink-2">{matching ? `${matching} of ${roles.length} match you` : `${roles.length} open, none in your line of work`}</p>
          )}
        </div>
        {!readOnly && (board || read) && (
          <Button
            variant="tertiary"
            size="sm"
            className="text-primary"
            busy={is("roles")}
            onClick={() => void run("roles", () => ok(client.POST("/api/companies/{company_id}/open-roles", { params: { path: { company_id: company.id } } })), { done: "Open roles checked again.", fail: "Their job board couldn't be read just now. Try again later." })}
          >
            {!is("roles") && <RefreshCw className="size-4" aria-hidden />} Check again
          </Button>
        )}
      </div>
      {!read ? (
        <p className="mt-3 text-body text-ink-2">{board ? "Their job board couldn't be read last time." : "None listed: research found no job board or careers page of theirs to read them from. A role named only in news or search results is not listed until their own pages show it; researching the company again looks for those pages."}</p>
      ) : roles.length === 0 ? (
        <p className="mt-3 text-body text-ink-2">No open roles right now.</p>
      ) : (
        <ul className="mt-2 divide-y divide-line">
          {roles.map((r, i) => (
            <li key={`${r.title}-${i}`} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-3">
              <span className="min-w-0 text-body text-ink">
                {r.match && (
                  <span className="mr-1.5 inline-flex items-center gap-0.5 align-middle text-label font-semibold text-good">
                    <Check className="size-3.5" aria-hidden /> Match
                  </span>
                )}
                <RoleTitleLink title={r.title ?? ""} url={r.url} fallbackUrl={fallbackOf(r).url} fallbackLabel={fallbackOf(r).label} className="font-medium" />
                {[where(r), r.published ? `posted ${shortDay(r.published)}` : ""].filter(Boolean).map((x) => ` — ${x}`).join("")}
              </span>
            </li>
          ))}
        </ul>
      )}
      {ycJobsUrl && (
        <div className="mt-2 border-t border-line pt-3">
          <a href={ycJobsUrl} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-6 items-center gap-1 text-body font-semibold text-primary hover:underline">
            More roles on their startup jobs board <ExternalLink className="size-4" aria-hidden />
            <span className="sr-only"> (opens in a new tab)</span>
          </a>
        </div>
      )}
    </Card>
  );
}

// The API's outcomes, worded as the screen words them. "No reply" is no outcome recorded.
const choicesFor = (mode: Mode): { value: OutcomeValue | null; label: string }[] => [
  { value: null, label: "No reply" },
  ...outcomesFor(mode).map((value) => ({ value, label: mode === "job" && value === "no" ? "Not a fit" : outcomeLabel(mode, value) })),
];

export function OutcomeCard({ companyId, outcome, readOnly }: { companyId: string; outcome: Schemas["OutcomeOut"] | null | undefined; readOnly: boolean }) {
  const { run, is } = useAct();
  const { mode, words } = useMode();
  const saved = outcome?.outcome ?? null;
  const [picked, setPicked] = useState<OutcomeValue | null>(saved);
  useEffect(() => setPicked(saved), [saved]);
  const put = (value: OutcomeValue | null) => ok(client.PUT("/api/companies/{company_id}/outcome", { params: { path: { company_id: companyId } }, body: { outcome: value } }));
  return (
    <Card as="section" aria-labelledby="outcome" className="p-5">
      <h2 id="outcome" className="text-title font-semibold text-ink">
        What came of it
      </h2>
      <p className="mb-4 text-body text-ink-2">Your own record. The engine never reads it.</p>
      <div role="group" aria-label="What came of it" className="flex flex-wrap gap-2">
        {choicesFor(mode).map((c) => (
          <button
            key={c.label}
            type="button"
            aria-pressed={c.value === null ? picked === null && !!outcome : picked === c.value}
            disabled={readOnly}
            onClick={() => setPicked(c.value)}
            className={cx(
              "min-h-10 rounded-control border px-4 text-body transition-colors duration-150 disabled:cursor-not-allowed",
              (c.value === null ? picked === null && !!outcome : picked === c.value) ? "border-line-strong bg-surface-3 font-semibold text-ink" : "border-line bg-surface text-ink-2 hover:bg-surface-2",
            )}
          >
            {c.label}
          </button>
        ))}
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        {outcome?.updated_at && <span className="text-small text-ink-2">Saved {shortDay(outcome.updated_at)}</span>}
        {!readOnly && (
          <Button
            variant="secondary"
            size="sm"
            busy={is("outcome")}
            disabled={picked === saved}
            onClick={() => void run("outcome", () => put(picked), { done: mode === "job" ? "Saved. Reports counts it." : `Saved. ${words.reports} counts it.`, undo: () => put(saved) })}
          >
            Save
          </Button>
        )}
      </div>
    </Card>
  );
}

/** Their public page for this company: live, a draft, or taken down for good. Left out when there is none. */
/** `archived` leaves "Take it down" (a live page stays live) and drops editing. */
export function ProofCard({ company, readOnly, archived }: { company: Company; readOnly: boolean; archived?: boolean }) {
  const queryClient = useQueryClient();
  const { run, is } = useAct();
  const [asking, setAsking] = useState(false);
  const path = { params: { path: { company_id: company.id } } };
  const page = useQuery({
    queryKey: ["proof-page", company.id],
    retry: (n, e) => !(e instanceof ApiProblem && e.status === 404) && n < 2,
    queryFn: () => ok(client.GET("/api/companies/{company_id}/proof-page", path)),
  });
  if (page.isPending) return <Block className="h-40" />;
  if (page.isError || !page.data) return null;
  const p = page.data;
  const short = (company.name ?? company.domain).split(/\s+/)[0];
  const href = p.address ? (p.address.startsWith("http") ? p.address : `${window.location.origin}${p.address.startsWith("/") ? "" : "/"}${p.address}`) : null;
  const edit = !readOnly && !archived && p.state !== "withdrawn" && (
    <Link to="/leads/$companyId/page" params={{ companyId: company.id }} className={buttonClass("secondary")}>
      Edit page
    </Link>
  );
  const withdraw = async () => {
    const done = await run("withdraw", () => ok(client.POST("/api/companies/{company_id}/proof-page/withdraw", path)), {
      done: "Taken down. Its address no longer works.",
      after: () => void queryClient.invalidateQueries({ queryKey: ["proof-page", company.id] }),
    });
    if (done) setAsking(false);
  };
  return (
    <Card as="section" aria-labelledby="proof" className="p-5">
      <div className="mb-2 flex items-start justify-between gap-3">
        <h2 id="proof" className="text-title font-semibold text-ink">
          Your page for {short}
        </h2>
        {p.state === "published" ? (
          <span className="inline-flex min-h-6 shrink-0 items-center gap-1 rounded-full bg-good-soft px-2.5 text-label font-semibold text-good">
            <Globe className="size-3.5" aria-hidden /> Live
          </span>
        ) : p.state === "withdrawn" ? (
          <span className="inline-flex min-h-6 shrink-0 items-center gap-1 rounded-full bg-error-soft px-2.5 text-label font-semibold text-error">
            <EyeOff className="size-3.5" aria-hidden /> Taken down
          </span>
        ) : (
          <span className="inline-flex min-h-6 shrink-0 items-center gap-1 rounded-full bg-surface-3 px-2.5 text-label font-semibold text-ink-2">
            <PenLine className="size-3.5" aria-hidden /> Draft
          </span>
        )}
      </div>
      {p.state === "published" && (
        <>
          <p className="text-small text-ink-2">
            <span className="tnum">{p.views ?? 0}</span> {p.views === 1 ? "view" : "views"}
            {p.published_at && ` · published ${shortDay(p.published_at)}`}
          </p>
          <p className="text-small text-muted">Mail scanners open links too, so this can be higher than the number of people.</p>
          {href && (
            <div className="mt-2 flex min-w-0 items-center gap-2">
              <a href={href} target="_blank" rel="noopener noreferrer" className="block min-w-0 truncate text-body font-semibold text-primary hover:underline">
                {href.replace(/^https?:\/\//, "")}
              </a>
              <CopyAddress href={href} />
            </div>
          )}
          {!readOnly && (
            <div className="mt-4 flex flex-wrap items-center gap-3">
              {edit}
              <Button variant="tertiary" className="text-error hover:text-error" onClick={() => setAsking(true)}>
                Take it down
              </Button>
            </div>
          )}
        </>
      )}
      {p.state === "draft" && (
        <>
          <p className="text-body text-ink-2">Not published yet. Nobody can see it.</p>
          {edit && <div className="mt-4">{edit}</div>}
        </>
      )}
      {p.state === "withdrawn" && <p className="text-body text-ink-2">Taken down{p.withdrawn_at ? ` ${shortDay(p.withdrawn_at)}` : ""}. Its address no longer works and never will again.</p>}
      <ConfirmDialog open={asking} danger title="Take this page down for good?" confirmLabel="Take it down" busy={is("withdraw")} onCancel={() => setAsking(false)} onConfirm={() => void withdraw()}>
        Its address stops working for good: anyone who opens the link sees that the page is gone, and it cannot be put back up. A note that still carries the link will point to nothing.
      </ConfirmDialog>
    </Card>
  );
}

/** Copies the page's address; says so, or says to select it when the browser refuses. */
function CopyAddress({ href }: { href: string }) {
  const toast = useToast();
  const copy = () =>
    navigator.clipboard.writeText(href).then(
      () => toast({ message: "Copied." }),
      () => toast({ tone: "error", message: "Your browser did not allow copying. Select the address instead." }),
    );
  return (
    <Tooltip text={hint("copy")}>
      <Button variant="tertiary" size="sm" aria-label="Copy the address" onClick={() => void copy()}>
        <Copy className="size-4" aria-hidden />
      </Button>
    </Tooltip>
  );
}
