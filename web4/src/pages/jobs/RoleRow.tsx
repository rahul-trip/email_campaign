import { Link } from "@tanstack/react-router";
import { CircleCheck, RefreshCw } from "lucide-react";
import type { components } from "../../api/schema";
import { shortDay } from "../../lib/format";
import { StatusBadge } from "../../ui/badges";
import { buttonClass } from "../../ui/core";
import { LeadIcon } from "../../ui/LeadIcon";
import { CompanyPeople } from "../../ui/Connections";
import { RoleTitleLink } from "../../ui/RoleLink";

export type Role = components["schemas"]["OpenRoleItemOut"];

/** "posted 5 Dec" for a date; a posting that gives only words keeps them; nothing when unknown. */
function posted(published: string): string {
  if (!published) return "";
  const day = /^\d{4}-\d{2}-\d{2}/.test(published) ? shortDay(published) : "";
  return `posted ${day || published}`;
}

/** Where the role came from: an applicant-tracking board, the company's own careers page, or a web search alone (a job site that is linked, never read). */
const SOURCE: Record<Role["source"], string> = { board: "from their job board", page: "from their careers page", search_link: "found by search, on the employer's page" };
const REMOTE: Record<Role["remote"], string> = { yes: "Remote", no: "On site", unknown: "" };

/**
 * One open role: title and company, where and when, why it suits the person, and on the right whom
 * there is to write to and the posting itself. "Review note" (the page's only primary) shows only
 * when an intro note for the company waits in To approve.
 */
export function RoleRow({ role, draft }: { role: Role; draft: string | undefined }) {
  const facts = [role.place, REMOTE[role.remote], posted(role.published), SOURCE[role.source]].filter(Boolean).join(" · ");
  return (
    <li className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:gap-4 sm:px-6">
      <div className="flex min-w-0 flex-1 items-start gap-3">
        <LeadIcon domain={role.domain} name={role.company_name} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
            <RoleTitleLink title={role.title} url={role.url} fallbackUrl={role.listed_on} fallbackLabel={role.source === "page" ? "Listed on their careers page" : role.source === "search_link" ? "Listed on the employer's page" : "Listed on their job board"} className="text-title font-semibold text-ink" />
            <Closeness value={role.closeness} />
            {role.company_id ? (
              <Link to="/leads/$companyId" params={{ companyId: role.company_id }} className="text-body text-ink-2 hover:text-ink hover:underline">
                {role.company_name}
              </Link>
            ) : (
              <span className="text-body text-ink-2">{role.company_name}</span>
            )}
          </div>
          {facts && <div className="mt-1 text-small text-ink-2">{facts}</div>}
          {role.why && <div className="mt-1 text-small text-muted">{role.why}</div>}
          {role.company_id && role.contact !== "none" && <CompanyPeople companyId={role.company_id} companyName={role.company_name} className="mt-1" />}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 sm:justify-end">
        <Contact contact={role.contact} draft={draft} />
      </div>
    </li>
  );
}

/** How close the role is to the person's target: a close match is good news, a related one is worth a look. */
function Closeness({ value }: { value: Role["closeness"] }) {
  if (value === "close") return <StatusBadge kind="pass" label="Close match" className="self-center" />;
  return <span className="inline-flex min-h-6 items-center self-center rounded-full bg-primary-soft px-2.5 text-label font-semibold whitespace-nowrap text-primary-on-soft">Related</span>;
}

function Contact({ contact, draft }: { contact: Role["contact"]; draft: string | undefined }) {
  if (draft)
    return (
      <span className="inline-flex flex-wrap items-center gap-3">
        <span className="inline-flex items-center gap-1.5 text-small font-medium text-good">
          <CircleCheck className="size-4" aria-hidden /> Note ready
        </span>
        <Link to="/review" search={{ message: draft } as never} className={buttonClass("primary", "sm")}>
          Review note
        </Link>
      </span>
    );
  if (contact === "searching")
    return (
      <span className="inline-flex items-center gap-1.5 text-small font-medium text-working">
        <RefreshCw className="size-4" aria-hidden /> Finding a contact
      </span>
    );
  if (contact === "ready") return <span className="text-small font-medium text-ink-2">Someone to write to</span>;
  return <span className="text-small text-muted">No contact yet — apply on their page</span>;
}
