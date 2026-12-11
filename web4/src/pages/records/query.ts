import { client, ok, type Schemas } from "../../api/client";
import type { operations } from "../../api/schema";
import { HOLD_REASONS, LEAD_STATUSES } from "../../lib/status";
import { num, str, TAB_BUCKET, TAB_LABEL, type SearchBag, type TabKey } from "./data";

/** The filters a list holds in its link, each of which can be taken away on its own. */
export type FilterKey = "tab" | "q" | "status" | "hold" | "plan" | "outcome" | "country" | "source" | "fit" | "hot" | "roles" | "added" | "campaign";
export const PAGE_SIZE = 25;

type ListParams = NonNullable<operations["companies_api_companies_get"]["parameters"]["query"]>;
export type OutcomeFilter = NonNullable<ListParams["outcome"]>;
const OUTCOME_FILTERS: readonly OutcomeFilter[] = ["any", "none", "replied", "interview", "not_here", "no", "meeting", "not_now"];
export type PlanFilter = NonNullable<ListParams["plan"]>;
const PLAN_FILTERS: readonly PlanFilter[] = ["any", "approve", "linkedin", "add_person", "retry", "wait", "skip"];
export const SOURCES: Record<Schemas["CompanySource"], string> = {
  discovery: "Found by a search",
  manual: "Added by you",
  import: "Imported",
  referral: "Referral",
};

const oneOf = <T extends string>(allowed: readonly T[], v: unknown): T | undefined => allowed.find((x) => x === str(v));
export const ADDED = ["1", "7", "30"] as const;
const yes = (v: unknown) => v === true || v === "true";

/** What came of the record (`?outcome=` from Reports' "What came of it"); anything else in the link is ignored. */
export const outcomeOf = (s: SearchBag): OutcomeFilter | undefined => oneOf(OUTCOME_FILTERS, s.outcome);

/** `?tab=`, or an older link's `?bucket=`. */
export const tabOf = (s: SearchBag): TabKey => {
  const tab = str(s.tab);
  if (tab && tab in TAB_BUCKET) return tab as TabKey;
  const bucket = str(s.bucket);
  return (bucket && (Object.keys(TAB_BUCKET) as TabKey[]).find((t) => TAB_BUCKET[t] === bucket)) || "all";
};
const SORT_KEYS = ["newest", "fit", "updated", "name", "status", "country", "source", "priority"] as const;
export const sortOf = (s: SearchBag) => oneOf(SORT_KEYS, s.sort) ?? "newest";
/** `?dir=asc|desc`; none is the server's own order for that sort. */
export const directionOf = (s: SearchBag) => oneOf(["asc", "desc"] as const, s.dir);

/** `?plan=due` is "due now"; `?plan=` is also a choice or `any` (has a plan), with or without `?plan_due=`. */
export const planOf = (s: SearchBag) => ({
  plan: oneOf(PLAN_FILTERS, s.plan),
  due: s.plan === "due" || yes(s.plan_due) ? true : s.plan_due === false || s.plan_due === "false" ? false : undefined,
});

/**
 * The list route's query for the link's filters; `omit` leaves one filter out (to count what
 * removing it would show). A value the server would refuse is left out. `hold_reason`, `view=hot`
 * and `bucket` are read as well, so older links keep their meaning.
 */
export function listQuery(s: SearchBag, omit?: FilterKey) {
  const on = (k: FilterKey) => k !== omit;
  const planned = planOf(s);
  const country = str(s.country);
  const fit = num(s.fit);
  return {
    archived: tabOf(s) === "archived" || undefined,
    bucket: on("tab") ? TAB_BUCKET[tabOf(s)] : undefined,
    q: on("q") ? str(s.q) : undefined,
    status: (on("status") ? oneOf(LEAD_STATUSES, s.status) : undefined) as Schemas["CompanyStatus"] | undefined,
    hold_reason: (on("hold") ? oneOf(HOLD_REASONS, s.hold ?? s.hold_reason) : undefined) as Schemas["HoldReason"] | undefined,
    plan: on("plan") ? planned.plan : undefined,
    plan_due: on("plan") ? planned.due : undefined,
    outcome: on("outcome") ? outcomeOf(s) : undefined,
    country: on("country") && country && /^[a-z]{2}$/i.test(country) ? country.toUpperCase() : undefined,
    source: (on("source") ? oneOf(Object.keys(SOURCES), s.source) : undefined) as Schemas["CompanySource"] | undefined,
    min_fit: on("fit") && fit !== undefined && Number.isInteger(fit) && fit >= 0 && fit <= 100 ? fit : undefined,
    hot: on("hot") && (yes(s.hot) || s.view === "hot") ? true : undefined,
    added_days: on("added") && oneOf(ADDED, String(s.added)) ? Number(s.added) : undefined,
    matching_roles: on("roles") && yes(s.roles) ? true : undefined,
    // `?campaign=` from the campaign page's "See its leads": that campaign's leads only.
    campaign_id: on("campaign") ? str(s.campaign) : undefined,
  };
}

/** What takes each filter out of the link, older names included. */
export const CLEAR: Record<FilterKey, SearchBag> = {
  tab: { tab: undefined, bucket: undefined },
  q: { q: undefined },
  status: { status: undefined },
  hold: { hold: undefined, hold_reason: undefined },
  plan: { plan: undefined, plan_due: undefined },
  outcome: { outcome: undefined },
  country: { country: undefined },
  source: { source: undefined },
  fit: { fit: undefined },
  hot: { hot: undefined, view: undefined },
  roles: { roles: undefined },
  added: { added: undefined },
  campaign: { campaign: undefined },
};

export type View = { key: string; label: string; search: SearchBag };

/** The fixed views: each is exactly this set of filters and no other. The server saves none. */
export const viewsFor = (job: boolean): View[] => [
  { key: "ready", label: "Ready for you", search: { tab: "waiting" } },
  { key: "hot", label: job ? "Best matches" : "Hot", search: { hot: true } },
  { key: "working", label: "Working on it", search: { tab: "working" } },
  // Only the ones where a step broke on every try: a retry, or "nobody to write to", is not a failure.
  { key: "failed", label: "Failed", search: { tab: "held", status: "failed" } },
  // Approved, a draft in the mailbox, replied or finished: not every one is sent yet.
  { key: "done", label: "Approved & later", search: { tab: "done" } },
  { key: "screened", label: "Screened out", search: { tab: "stopped" } },
  { key: "all", label: "All", search: {} },
];

/** The view the link's filters are exactly, else the tab alone, else "Custom". */
export function viewName(s: SearchBag, views: View[]): string {
  const now = JSON.stringify(listQuery(s));
  const match = views.find((v) => JSON.stringify(listQuery(v.search)) === now);
  if (match) return match.label;
  const tab = tabOf(s);
  return now === JSON.stringify(listQuery({ tab })) ? TAB_LABEL[tab] : "Custom";
}

/** How many match, with how many each of some filters and each bucket would give: one request. */
export const filterCounts = (query: ReturnType<typeof listQuery>) => ok(client.GET("/api/companies/counts", { params: { query } }));
