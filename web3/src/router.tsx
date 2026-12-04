import { createRootRoute, createRoute, createRouter, lazyRouteComponent, Outlet, redirect } from "@tanstack/react-router";
import { NotFound } from "./app/NotFound";
import { Shell } from "./app/Shell";
import { TodayPage } from "./pages/Today";

export const SETTINGS_TABS = ["setup", "profile", "mailboxes", "limits", "plan", "team", "integrations", "account"] as const;
export type SettingsTab = (typeof SETTINGS_TABS)[number];
export type LinkedInSearch = { state?: "drafted" | "sent" | "skipped"; q?: string; hot?: boolean; email?: "none" | "has"; fit?: number; country?: string; sort?: "fit" | "newest" | "company"; dir?: "asc" | "desc" };
export type LeadsSearch = { q?: string; status?: string; hold?: string; page?: number; view?: string; bucket?: string; sort?: string; dir?: "asc" | "desc"; source?: string; country?: string; fit?: number; plan?: string; roles?: true; outcome?: string };

export type JobsSearch = { closeness?: "close" | "related"; q?: string };

const root = createRootRoute({
  notFoundComponent: NotFound,
  component: () => (
    <Shell>
      <Outlet />
    </Shell>
  ),
});

type Component = Parameters<typeof createRoute>[0]["component"];
const page = <P extends string>(path: P, component: Component) => createRoute({ getParentRoute: () => root, path, component });
const lazy = (load: () => Promise<Record<string, unknown>>, name: string) => lazyRouteComponent(load as () => Promise<Record<string, () => React.JSX.Element>>, name);
const text = (value: unknown): string | undefined => (typeof value === "string" && value.trim() ? value : undefined);

// The same paths as web2, so every bookmark, notification and emailed link keeps working.
const leads = createRoute({
  getParentRoute: () => root,
  path: "/leads",
  component: lazy(() => import("./pages/Leads"), "LeadsPage"),
  validateSearch: (s: Record<string, unknown>): LeadsSearch => ({
    q: text(s.q),
    status: text(s.status),
    hold: text(s.hold),
    view: text(s.view),
    bucket: text(s.bucket),
    sort: text(s.sort),
    dir: s.dir === "asc" || s.dir === "desc" ? s.dir : undefined,
    source: text(s.source),
    country: text(s.country),
    fit: Number(s.fit) > 0 ? Math.min(100, Math.floor(Number(s.fit))) : undefined,
    plan: text(s.plan),
    roles: s.roles === true || s.roles === "true" ? true : undefined, // a job seeker's: with a matching open role
    outcome: text(s.outcome), // a job seeker's: what came of it
    page: Number(s.page) > 1 ? Math.floor(Number(s.page)) : undefined,
  }),
});
const linkedin = createRoute({
  getParentRoute: () => root,
  path: "/linkedin",
  component: lazy(() => import("./pages/LinkedIn"), "LinkedInPage"),
  validateSearch: (s: Record<string, unknown>): LinkedInSearch => ({
    state: s.state === "sent" || s.state === "skipped" ? s.state : undefined,
    q: text(s.q),
    hot: s.hot === true || s.hot === "true" || s.hot === 1 || s.hot === "1" ? true : undefined,
    email: s.email === "none" || s.email === "has" ? s.email : undefined,
    fit: Number(s.fit) > 0 ? Math.min(100, Math.floor(Number(s.fit))) : undefined,
    country: text(s.country),
    sort: s.sort === "newest" || s.sort === "company" || s.sort === "fit" ? s.sort : undefined,
    dir: s.dir === "asc" || s.dir === "desc" ? s.dir : undefined,
  }),
});
// A job seeker's open roles across every company found. A seller is shown "not found".
const jobs = createRoute({
  getParentRoute: () => root,
  path: "/jobs",
  component: lazy(() => import("./pages/Jobs"), "JobsPage"),
  validateSearch: (s: Record<string, unknown>): JobsSearch => ({
    closeness: s.closeness === "close" || s.closeness === "related" ? s.closeness : undefined,
    q: text(s.q),
  }),
});
const review = createRoute({
  getParentRoute: () => root,
  path: "/review",
  component: lazy(() => import("./pages/Review"), "ReviewPage"),
  validateSearch: (s: Record<string, unknown>): { message?: string } => ({ message: text(s.message) }),
});
const settings = createRoute({
  getParentRoute: () => root,
  path: "/settings",
  component: lazy(() => import("./pages/Settings"), "SettingsPage"),
  validateSearch: (s: Record<string, unknown>): { tab?: SettingsTab } => ({ tab: SETTINGS_TABS.find((t) => t === s.tab) }),
});
const lead = createRoute({
  getParentRoute: () => root,
  path: "/leads/$companyId",
  component: lazy(() => import("./pages/LeadDetail"), "LeadDetailPage"),
  validateSearch: (s: Record<string, unknown>): { tab?: "overview" | "people" | "journey" | "activity" } => ({ tab: s.tab === "people" || s.tab === "journey" || s.tab === "activity" ? s.tab : undefined }),
});
// The journey is a tab on the lead page now; the old address opens it.
const journey = createRoute({
  getParentRoute: () => root,
  path: "/leads/$companyId/journey",
  beforeLoad: ({ params }) => {
    throw redirect({ to: "/leads/$companyId", params, search: { tab: "journey" } });
  },
});
const mailboxes = createRoute({
  getParentRoute: () => root,
  path: "/mailboxes",
  beforeLoad: () => {
    throw redirect({ to: "/settings", search: { tab: "mailboxes" } });
  },
});

const routeTree = root.addChildren([
  page("/", TodayPage),
  review,
  page("/attention", lazy(() => import("./pages/Attention"), "AttentionPage")),
  leads,
  lead,
  journey,
  linkedin,
  jobs,
  page("/triage", lazy(() => import("./pages/Triage"), "TriagePage")),
  page("/targets", lazy(() => import("./pages/Targets"), "TargetsPage")),
  page("/runs", lazy(() => import("./pages/Runs"), "RunsPage")),
  page("/runs/$runId", lazy(() => import("./pages/RunDetail"), "RunDetailPage")),
  page("/onboarding", lazy(() => import("./pages/Onboarding"), "OnboardingPage")),
  page("/campaigns", lazy(() => import("./pages/Campaigns"), "CampaignsPage")),
  mailboxes,
  page("/reports", lazy(() => import("./pages/Reports"), "ReportsPage")),
  page("/compliance", lazy(() => import("./pages/Compliance"), "CompliancePage")),
  settings,
]);

export const makeRouter = (slug: string) => createRouter({ routeTree, basepath: `/w/${encodeURIComponent(slug)}`, defaultPreload: "intent" });

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof makeRouter>;
  }
}
