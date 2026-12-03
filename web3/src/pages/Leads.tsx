/**
 * Leads: saved views, filter pills, a clickable stage ribbon and a readable table. Every filter
 * lives in the URL so a view can be bookmarked or shared. Uses the list's server-side filters
 * (status, hold, search, fit, hot, source, country, sort) and the per-row summary (contact,
 * email status, AI credits used).
 */
import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { ArrowDown, ArrowUp, ArrowUpDown, Briefcase, ChevronLeft, ChevronRight, Flag, Flame, GitFork, Plus, Search, SlidersHorizontal, UserSearch, X } from "lucide-react";
import { useEffect, useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { isViewing, useCurrent } from "../app/session";
import type { LeadsSearch } from "../router";
import { matchingRoles } from "../components/OpenRoles";
import { cx } from "../lib/cx";
import { ago, credits, plainError, when } from "../lib/format";
import { OUTCOMES, OUTCOME_CHIP, OUTCOME_LABELS, type OutcomeValue } from "../lib/outcome";
import { PLAN_CHOICES, planChoice, planLabel } from "../lib/plan";
import { HOLD_REASONS, LEAD_STATUSES, companyStatus, describe, describeHold, emailStatus, leadStatus, stagesDone, stagesFor } from "../lib/status";
import { useKind, useSay } from "../lib/words";
import { Button, buttonClass, Card, Chip, Empty, Mono, PageHeader, Problem, Select, Skeleton } from "../ui/core";
import { FindPeopleDialog } from "../ui/FindPeople";
import { LeadIcon } from "../ui/lead";
import { FitRing } from "../ui/viz";
import { CompaniesGuide } from "./SeekerGuides";

const PAGE_SIZE = 25;
type Status = Schemas["CompanyOut"]["status"];
type Bucket = Schemas["CompanyOut"]["bucket"];
type PlanFilter = "any" | Schemas["PlanOut"]["choice"];
type OutcomeFilter = "any" | "none" | OutcomeValue;
type Hold = NonNullable<Schemas["CompanyOut"]["hold_reason"]>;
type Source = "discovery" | "manual" | "import" | "referral";

/** Saved views: each is a set of filters, so the view and the URL always agree. */
const VIEWS: { key: string; label: string; filters: Partial<LeadsSearch>; count?: string }[] = [
  { key: "ready", label: "Ready for you", filters: { bucket: "ready" }, count: "ready" },
  { key: "hot", label: "Hot", filters: { view: "hot", sort: "fit" } },
  { key: "working", label: "Working on it", filters: { bucket: "working" }, count: "working" },
  { key: "decision", label: "Failed leads", filters: { bucket: "decision" }, count: "decision" },
  { key: "done", label: "Approved & sent", filters: { bucket: "done" }, count: "done" },
  { key: "screened", label: "Screened out", filters: { bucket: "screened_out" }, count: "screened_out" },
  { key: "all", label: "All", filters: {} },
];
/** The views a job seeker reads in their own words. */
const SEEKER_VIEW: Record<string, string> = { hot: "Best matches", decision: "Failed companies" };
type SortKey = "newest" | "fit" | "updated" | "name" | "status" | "country" | "source" | "priority";
/** Each sortable column and the direction it starts in (the server's natural order). */
const SORTS: [SortKey, string, "asc" | "desc"][] = [
  ["newest", "Date added", "desc"],
  ["updated", "Last changed", "desc"],
  ["fit", "Fit score", "desc"],
  ["name", "Name", "asc"],
  ["status", "Status", "asc"],
  ["country", "Country", "asc"],
  ["source", "Source", "asc"],
  ["priority", "Priority", "asc"],
];
const RIBBON = ["new", "researched", "qualified", "contacts_found", "email_ready", "copy_ready", "approved", "in_sequence", "replied"];
const SOURCES: [Source, string][] = [
  ["discovery", "Discovery"],
  ["manual", "Added by you"],
  ["import", "Uploaded"],
  ["referral", "Referral"],
];

const OUTCOME_TONE: Record<OutcomeValue, "good" | "primary" | "neutral"> = { replied: "primary", interview: "good", not_here: "neutral", no: "neutral" };

export function LeadsPage() {
  const kind = useKind();
  const say = useSay();
  const search = useSearch({ from: "/leads" });
  const navigate = useNavigate({ from: "/leads" });
  const page = search.page ?? 1;
  const set = (change: Partial<LeadsSearch>) => void navigate({ search: (prev) => ({ ...prev, page: undefined, ...change }), replace: true });

  const [typed, setTyped] = useState(search.q ?? "");
  useEffect(() => setTyped(search.q ?? ""), [search.q]);
  useEffect(() => {
    const timer = window.setTimeout(() => {
      if ((typed.trim() || undefined) !== search.q) set({ q: typed.trim() || undefined });
    }, 300);
    return () => window.clearTimeout(timer);
  });

  const leads = useQuery({
    queryKey: ["companies", search],
    queryFn: () =>
      ok(
        client.GET("/api/companies", {
          params: {
            query: {
              q: search.q,
              status: search.status as Status | undefined,
              hold_reason: search.hold as Hold | undefined,
              hot: search.view === "hot" ? true : undefined,
              bucket: search.bucket as Bucket | undefined,
              source: search.source as Source | undefined,
              country: search.country,
              min_fit: search.fit,
              plan: search.plan === "due" ? "any" : (search.plan as PlanFilter | undefined),
              plan_due: search.plan === "due" ? true : undefined,
              matching_roles: say(undefined, search.roles),
              outcome: say(undefined, search.outcome as OutcomeFilter | undefined),
              sort: (search.sort as SortKey | undefined) ?? "newest",
              direction: search.dir,
              include: "summary",
              limit: PAGE_SIZE,
              offset: (page - 1) * PAGE_SIZE,
            },
          },
        }),
      ),
    placeholderData: (previous) => previous,
    refetchInterval: 15000,
  });
  const status = useQuery({ queryKey: ["status"], queryFn: () => ok(client.GET("/api/status")), refetchInterval: 10000 });

  const [finding, setFinding] = useState(false);
  const { workspace } = useCurrent();
  const total = leads.data?.total ?? 0;
  const items = leads.data?.items ?? [];
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const advancedCount = [search.hold, search.source, search.fit, search.country, search.plan, say(undefined, search.outcome)].filter(Boolean).length;
  const [moreOpen, setMore] = useState(advancedCount > 0);
  const filtered = Boolean(search.q || search.bucket || search.status || search.hold || search.view || search.source || search.country || search.fit || search.plan || say(undefined, search.roles || search.outcome));
  const activeView = VIEWS.find((v) => Object.entries(v.filters).every(([k, val]) => search[k as keyof LeadsSearch] === val) && (v.key !== "all" || !filtered))?.key;
  const by = status.data?.by_status ?? {};
  const sortNow = (search.sort as SortKey | undefined) ?? "newest";
  const dirNow = search.dir ?? SORTS.find(([key]) => key === sortNow)![2];
  /** A column header that sorts by it; pressed again, it reverses. */
  const SortHead = ({ by: key, children, className }: { by: SortKey; children: string; className?: string }) => {
    const active = sortNow === key;
    const Icon = !active ? ArrowUpDown : dirNow === "asc" ? ArrowUp : ArrowDown;
    return (
      <th className={className} aria-sort={active ? (dirNow === "asc" ? "ascending" : "descending") : "none"}>
        <button
          type="button"
          onClick={() => set({ sort: key === "newest" ? undefined : key, dir: active ? (dirNow === "asc" ? "desc" : "asc") : undefined })}
          className={cx("inline-flex items-center gap-1 uppercase hover:text-ink", active && "text-ink")}
        >
          {children}
          <Icon className={cx("size-3", !active && "opacity-50")} aria-hidden />
        </button>
      </th>
    );
  };
  const ribbonTotal = RIBBON.reduce((a, s) => a + (by[s] ?? 0), 0);

  return (
    <>
      <PageHeader
        title={say("Leads", "Companies")}
        subtitle={say(false, true) ? "Every company found for you." : leads.isSuccess ? `${total.toLocaleString()} ${filtered ? "matching " : ""}compan${total === 1 ? "y" : "ies"}` : "Loading…"}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {items.length > 0 && !isViewing(workspace) && (
              <Button variant="secondary" onClick={() => setFinding(true)} title={say("Search the leads shown here (the first 20) for more people: recruiters, a head of engineering, any role. You choose whether to find their email, write a LinkedIn message, or both", "Search the companies shown here (the first 20) for more people: recruiters, a head of engineering, any role. You choose whether to find their work address, write a LinkedIn message, or both")}>
                <UserSearch className="size-4" aria-hidden /> Find more people{items.length > 1 ? ` (${Math.min(items.length, 20)})` : ""}
              </Button>
            )}
            <Link to="/targets" className={buttonClass("primary", "md", say(undefined, "sm:hidden"))}>
              <Plus className="size-4" aria-hidden /> {say("Add leads", "Add companies")}
            </Link>
          </div>
        }
      />
      <CompaniesGuide />
      {finding && <FindPeopleDialog targets={items.slice(0, 20).map((c) => ({ id: c.id, name: c.name ?? c.domain }))} onClose={() => setFinding(false)} onDone={() => void leads.refetch()} />}

      {/* Saved views */}
      <div className="mb-4 flex flex-wrap gap-2" role="tablist" aria-label="Views">
        {VIEWS.map((v) => (
          <button
            key={v.key}
            type="button"
            role="tab"
            aria-selected={activeView === v.key}
            onClick={() => void navigate({ search: { ...v.filters }, replace: true })}
            className={cx("press inline-flex h-9 items-center gap-1.5 rounded-full border px-4 text-small font-semibold", activeView === v.key ? "border-primary bg-primary-soft text-primary" : "border-line-strong bg-surface text-ink-2 hover:text-ink")}
          >
            {v.key === "hot" && <Flame className="size-3.5" aria-hidden />}
            {say(v.label, SEEKER_VIEW[v.key] ?? v.label)}
            {v.count && <span className="tnum text-muted">{status.data?.buckets?.[v.count] ?? 0}</span>}
          </button>
        ))}
      </div>

      {/* Stage ribbon: each segment's width is how many leads sit there; click to filter. */}
      {ribbonTotal > 0 && say(true, false) && (
        <div className="mb-4 flex h-3 overflow-hidden rounded-full bg-surface-3" aria-label={say("Leads by stage", "Companies by stage")}>
          {RIBBON.filter((s) => by[s]).map((s) => (
            <button
              key={s}
              type="button"
              title={`${describe(leadStatus, s, kind).label}: ${by[s]}`}
              onClick={() => set({ status: s, view: undefined })}
              className={cx("h-full transition-opacity hover:opacity-80", search.status === s && "ring-2 ring-ink ring-inset")}
              style={{ width: `${((by[s] ?? 0) / ribbonTotal) * 100}%`, background: `var(--${describe(leadStatus, s).family}-dot)` }}
            />
          ))}
        </div>
      )}

      <Card data-tour="leads-list" className="overflow-hidden">
        <div className="grid grid-cols-2 items-center gap-2 border-b border-line bg-surface-2 p-3 sm:flex sm:flex-wrap">
          <div className="relative col-span-2 min-w-[220px] flex-1 sm:max-w-sm">
            <Search className="absolute top-3 left-3 size-4 text-faint" aria-hidden />
            <input
              aria-label="Search by company or domain"
              value={typed}
              onChange={(e) => setTyped(e.target.value)}
              placeholder="Search by company or website"
              className="h-10 w-full rounded-[var(--radius-control)] border border-line-strong bg-surface pr-3 pl-9 text-body text-ink outline-none focus:border-primary focus:shadow-[0_0_0_3px_var(--primary-soft)]"
            />
          </div>
          <Select aria-label="Status" value={search.status ?? ""} onChange={(e) => set({ status: e.target.value || undefined, hold: e.target.value === "held" ? search.hold : undefined })} className="w-full sm:w-auto">
            <option value="">Any status</option>
            {LEAD_STATUSES.map((s) => (
              <option key={s} value={s}>
                {describe(leadStatus, s, kind).label}
              </option>
            ))}
          </Select>
          <Button variant="secondary" aria-expanded={moreOpen} onClick={() => setMore(!moreOpen)} className="h-10">
            <SlidersHorizontal className="size-4" aria-hidden /> Filters
            {advancedCount > 0 && <span className="tnum rounded-full bg-primary px-1.5 text-label text-primary-ink">{advancedCount}</span>}
          </Button>
          {say(
            null,
            <Button variant="secondary" aria-pressed={Boolean(search.roles)} onClick={() => set({ roles: search.roles ? undefined : true })} className={cx("col-span-2 h-10", search.roles && "border-primary bg-primary-soft text-primary")}>
              <Briefcase className="size-4" aria-hidden /> Matching roles
            </Button>,
          )}
          <div className="col-span-2 flex items-center gap-1 sm:col-span-1 sm:ml-auto">
            <Select aria-label="Sort by" value={search.sort ?? "newest"} onChange={(e) => set({ sort: e.target.value === "newest" ? undefined : e.target.value, dir: undefined })} className="min-w-0 flex-1 sm:w-auto sm:flex-none">
              {SORTS.map(([key, label]) => (
                <option key={key} value={key}>
                  Sort: {label}
                </option>
              ))}
            </Select>
            <Button variant="secondary" aria-label={`Sort direction: ${dirNow === "asc" ? "ascending" : "descending"}`} title="Reverse the order" onClick={() => set({ dir: dirNow === "asc" ? "desc" : "asc" })} className="h-10 px-3">
              {dirNow === "asc" ? <ArrowUp className="size-4" aria-hidden /> : <ArrowDown className="size-4" aria-hidden />}
            </Button>
          </div>
          {filtered && (
            <Button variant="ghost" size="sm" onClick={() => void navigate({ search: {}, replace: true })}>
              <X className="size-3.5" aria-hidden /> Clear
            </Button>
          )}
          {moreOpen && <div className="col-span-2 grid grid-cols-2 items-center gap-2 border-t border-line pt-3 sm:flex sm:basis-full sm:flex-wrap">
          <Select aria-label="Hold reason" value={search.hold ?? ""} onChange={(e) => set({ hold: e.target.value || undefined, status: e.target.value ? "held" : search.status })} className="w-full sm:w-auto">
            <option value="">Any hold</option>
            {HOLD_REASONS.map((h) => (
              <option key={h} value={h}>
                {describeHold(h, kind).label}
              </option>
            ))}
          </Select>
          <Select aria-label="Source" value={search.source ?? ""} onChange={(e) => set({ source: e.target.value || undefined })} className="w-full sm:w-auto">
            <option value="">Any source</option>
            {SOURCES.map(([v, label]) => (
              <option key={v} value={v}>
                {label}
              </option>
            ))}
          </Select>
          <Select aria-label="Minimum fit" value={search.fit ?? ""} onChange={(e) => set({ fit: e.target.value ? Number(e.target.value) : undefined })} className="w-full sm:w-auto">
            <option value="">Any fit</option>
            {[60, 70, 80, 90].map((n) => (
              <option key={n} value={n}>
                Fit {n}+
              </option>
            ))}
          </Select>
          <Select aria-label="Plan" value={search.plan ?? ""} onChange={(e) => set({ plan: e.target.value || undefined })} className="w-full sm:w-auto">
            <option value="">Any or no plan</option>
            <option value="any">Has a plan</option>
            <option value="due">Plan due now</option>
            {PLAN_CHOICES.map((c) => (
              <option key={c} value={c}>
                Plan: {planChoice(c, kind)}
              </option>
            ))}
          </Select>
          {say(
            null,
            <Select aria-label="Outcome" value={search.outcome ?? ""} onChange={(e) => set({ outcome: e.target.value || undefined })} className="w-full sm:w-auto">
              <option value="">Any or no outcome</option>
              <option value="any">Any outcome</option>
              <option value="none">No answer recorded</option>
              {OUTCOMES.map((o) => (
                <option key={o} value={o}>
                  Outcome: {OUTCOME_LABELS[o]}
                </option>
              ))}
            </Select>,
          )}
          <input
            aria-label="Country code"
            value={search.country ?? ""}
            maxLength={2}
            placeholder="Country"
            onChange={(e) => set({ country: e.target.value.length === 2 ? e.target.value.toUpperCase() : undefined })}
            className="h-10 w-24 rounded-[var(--radius-control)] border border-line-strong bg-surface px-3 text-body uppercase outline-none focus:border-primary"
          />
          </div>}
        </div>

        <Problem error={leads.error} className="m-3" />
        {leads.isPending ? (
          <div className="p-5">
            <Skeleton rows={8} shape="table" />
          </div>
        ) : items.length === 0 ? (
          <Empty
            title={filtered ? say("No lead matches", "No company matches") : say("No leads yet", "No companies yet")}
            action={
              filtered ? undefined : (
                <Link to="/targets" className={buttonClass(say("primary", "secondary"))}>
                  {say("Add your first lead", "Add your first company")}
                </Link>
              )
            }
          >
            {filtered ? "Try another search or clear the filters." : say("Add a company by website, name, email or LinkedIn profile, or let discovery find some.", "Add a company by website, name or LinkedIn profile, or let a search find some.")}
          </Empty>
        ) : (
          <div className="relative overflow-x-auto">
            <table className="w-full text-left">
              <thead className="text-label font-semibold tracking-wide text-faint uppercase">
                <tr className="border-b border-line">
                  <SortHead by="name" className="px-4 py-3">
                    Company
                  </SortHead>
                  <SortHead by="status" className="hidden px-3 py-3 sm:table-cell">
                    Status
                  </SortHead>
                  <th className="hidden px-3 py-3 lg:table-cell">Stage</th>
                  <SortHead by="fit" className="px-3 py-3 text-center">
                    Fit
                  </SortHead>
                  <th className="hidden px-3 py-3 md:table-cell">Contact</th>
                  <th className="hidden px-3 py-3 xl:table-cell">{say("Email", "Address")}</th>
                  <th className="hidden px-3 py-3 text-right xl:table-cell">AI credits</th>
                  <SortHead by="updated" className="hidden px-3 py-3 xl:table-cell">
                    Changed
                  </SortHead>
                  <th className="hidden px-4 py-3 sm:table-cell">
                    <span className="sr-only">Links</span>
                  </th>
                </tr>
              </thead>
              <tbody className={cx("divide-y divide-line", leads.isFetching && leads.isPlaceholderData && "opacity-60")}>
                {items.map((company, row) => {
                  const hold = company.hold_reason ? describeHold(company.hold_reason, kind) : null;
                  const info = companyStatus(company, kind);
                  const s = company.summary;
                  return (
                    <tr key={company.id} className="group transition-colors hover:bg-surface-2">
                      <td className="px-4 py-3.5">
                        <div className="flex items-center gap-3">
                          <LeadIcon domain={company.domain} name={company.name ?? company.domain} />
                          <div className="min-w-0">
                            <Link to="/leads/$companyId" params={{ companyId: company.id }} className="font-semibold text-ink hover:text-primary">
                              {company.name ?? company.domain}
                            </Link>
                            <div className="flex items-center gap-1.5 text-small text-muted">
                              {company.name && <Mono>{company.domain}</Mono>}
                              {company.country_code && <span>{company.name ? "· " : ""}{company.country_code}</span>}
                              {company.priority !== 5 && <span title="Priority (1 is first)">· P{company.priority}</span>}
                            </div>
                            {kind === "job_seeker" && Boolean(company.matching_roles || company.outcome) && (
                              <div className="mt-1 flex flex-wrap gap-1.5">
                                {Boolean(company.matching_roles) && <Chip tone="good">{matchingRoles(company.matching_roles!)}</Chip>}
                                {company.outcome && (
                                  <span data-testid="outcome-tag">
                                    <Chip tone={OUTCOME_TONE[company.outcome.outcome]} title={`What came of it, saved ${ago(company.outcome.updated_at)}`}>
                                      <Flag className="size-3" aria-hidden /> {OUTCOME_CHIP[company.outcome.outcome]}
                                    </Chip>
                                  </span>
                                )}
                              </div>
                            )}
                            <div className="mt-1 sm:hidden">
                              <Chip tone={info.family}>{info.label}</Chip>
                              {hold && <span className="ml-2 text-small text-attention">{hold.label}</span>}
                            </div>
                          </div>
                        </div>
                      </td>
                      <td className="hidden px-3 py-3.5 sm:table-cell">
                        <Chip tone={info.family}>{info.label}</Chip>
                        {hold && <div className="mt-1 text-small text-attention">{hold.label}</div>}
                        {company.plan && (
                          <div className="mt-1" data-testid="plan-tag">
                            <Chip tone="primary" title={company.plan.note || undefined}>
                              Plan: {planLabel(company.plan, kind)}
                            </Chip>
                          </div>
                        )}
                        {company.status === "failed" && company.last_error && (info.family === "error" || kind !== "job_seeker") && (
                          // A job seeker's chip already says why, unless the step broke.
                          <div className={cx("mt-1 max-w-[16rem] truncate text-small", info.family === "error" ? "text-error" : "text-muted")} title={plainError(company.last_error)}>
                            {plainError(company.last_error)}
                          </div>
                        )}
                      </td>
                      <td className="hidden px-3 py-3.5 lg:table-cell">
                        <StageBar done={stagesDone(company.status)} />
                      </td>
                      <td className="px-3 py-3.5">
                        <div className="flex justify-center">
                          <FitRing score={company.fit_score} />
                        </div>
                      </td>
                      <td className="hidden px-3 py-3.5 md:table-cell">
                        {s?.contact_name ? (
                          <>
                            <div className="text-body text-ink">{s.contact_name}</div>
                            <div className="max-w-[14rem] truncate text-small text-muted">{s.contact_title}</div>
                          </>
                        ) : (
                          <span className="text-small text-faint">Not found yet</span>
                        )}
                      </td>
                      <td className="hidden px-3 py-3.5 xl:table-cell">{s?.email_status ? <Chip tone={describe(emailStatus, s.email_status, kind).family}>{describe(emailStatus, s.email_status, kind).label}</Chip> : <span className="text-small text-faint">—</span>}</td>
                      <td className="tnum hidden px-3 py-3.5 text-right text-small text-ink-2 xl:table-cell">{s ? credits(s.credits_milli) : "—"}</td>
                      <td className="hidden px-3 py-3.5 text-small whitespace-nowrap text-muted xl:table-cell">
                        <span title={`Added ${when(company.created_at)}`}>{ago(company.updated_at ?? company.created_at)}</span>
                      </td>
                      <td className="hidden px-4 py-3.5 text-right sm:table-cell">
                        <Link
                          to="/leads/$companyId"
                          params={{ companyId: company.id }}
                          search={{ tab: "journey" }}
                          data-tour={row === 0 ? "leads-journey" : undefined}
                          className="inline-flex items-center gap-1 text-small font-semibold text-primary opacity-70 group-hover:opacity-100 hover:underline"
                        >
                          <GitFork className="size-3.5" aria-hidden /> Journey
                        </Link>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {total > PAGE_SIZE && (
          <div className="flex items-center justify-between border-t border-line p-3 text-small text-muted">
            <span className="tnum">
              {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, total)} of {total.toLocaleString()}
            </span>
            <div className="flex items-center gap-2">
              <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => void navigate({ search: (prev) => ({ ...prev, page: page - 1 > 1 ? page - 1 : undefined }) })}>
                <ChevronLeft className="size-4" aria-hidden /> Previous
              </Button>
              <span className="tnum">
                {page} / {pages}
              </span>
              <Button variant="secondary" size="sm" disabled={page >= pages} onClick={() => void navigate({ search: (prev) => ({ ...prev, page: page + 1 }) })}>
                Next <ChevronRight className="size-4" aria-hidden />
              </Button>
            </div>
          </div>
        )}
      </Card>
    </>
  );
}

/** Eight small segments: how far along the main path a lead is. Off-path leads show none. */
export function StageBar({ done }: { done: number | null }) {
  const stages = stagesFor(useKind());
  if (done === null) return <span className="text-small text-faint">off the main path</span>;
  return (
    <div className="flex items-center gap-2" aria-label={`${done} of ${stages.length} stages done`} title={done < stages.length ? `Next: ${stages[done]}` : "All stages done"}>
      <div className="flex gap-0.5" aria-hidden>
        {stages.map((stage, i) => (
          <span key={stage} className={cx("h-1.5 w-3 rounded-full", i < done ? "bg-good-dot" : i === done ? "bg-working-dot" : "bg-surface-3")} />
        ))}
      </div>
      <span className="text-small text-muted">{done < stages.length ? stages[done] : "Done"}</span>
    </div>
  );
}
