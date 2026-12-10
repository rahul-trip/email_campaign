import { createRootRoute, createRoute, createRouter, lazyRouteComponent, Outlet, redirect } from "@tanstack/react-router";
import { NotFound } from "./app/NotFound";
import { Shell } from "./app/Shell";

// Each page is its own file to download, fetched the first time it opens (or when a link to it is
// hovered: `defaultPreload: "intent"`), so the first screen does not wait for every other page.
const BriefPage = lazyRouteComponent(() => import("./pages/Brief"), "BriefPage");
const CompliancePage = lazyRouteComponent(() => import("./pages/Compliance"), "CompliancePage");
const JobsPage = lazyRouteComponent(() => import("./pages/Jobs"), "JobsPage");
const SignalsPage = lazyRouteComponent(() => import("./pages/Signals"), "SignalsPage");
const LinkedInPage = lazyRouteComponent(() => import("./pages/LinkedIn"), "LinkedInPage");
const NeedsYouPage = lazyRouteComponent(() => import("./pages/NeedsYou"), "NeedsYouPage");
const OnboardingPage = lazyRouteComponent(() => import("./pages/Onboarding"), "OnboardingPage");
const ProofEditorPage = lazyRouteComponent(() => import("./pages/ProofEditor"), "ProofEditorPage");
const RecordPage = lazyRouteComponent(() => import("./pages/Record"), "RecordPage");
const RecordsPage = lazyRouteComponent(() => import("./pages/Records"), "RecordsPage");
const ReportsPage = lazyRouteComponent(() => import("./pages/Reports"), "ReportsPage");
const ReviewPage = lazyRouteComponent(() => import("./pages/Review"), "ReviewPage");
const SearchPage = lazyRouteComponent(() => import("./pages/Search"), "SearchPage");
const SearchesPage = lazyRouteComponent(() => import("./pages/Searches"), "SearchesPage");
const SettingsPage = lazyRouteComponent(() => import("./pages/Settings"), "SettingsPage");
const TargetsPage = lazyRouteComponent(() => import("./pages/Targets"), "TargetsPage");
const Today = lazyRouteComponent(() => import("./pages/Today"), "Today");
const TriagePage = lazyRouteComponent(() => import("./pages/Triage"), "TriagePage");

const root = createRootRoute({
  component: () => (
    <Shell>
      <Outlet />
    </Shell>
  ),
  notFoundComponent: NotFound,
});

// Loose search params: each page reads its own with `useSearch({ strict: false })` and writes with
// `navigate({ search })`, so a filter, a tab or a step lives in the address and survives a reload.
const page = <P extends string>(path: P, component: ReturnType<typeof lazyRouteComponent>) =>
  createRoute({ getParentRoute: () => root, path, component, validateSearch: (s: Record<string, unknown>) => s });

// Paths are web3's, so every old link still means the same thing.
const routeTree = root.addChildren([
  page("/", Today),
  page("/review", ReviewPage),
  page("/attention", NeedsYouPage),
  page("/leads", RecordsPage),
  page("/leads/$companyId", RecordPage),
  page("/leads/$companyId/page", ProofEditorPage),
  page("/targets", TargetsPage),
  page("/runs", SearchesPage),
  page("/runs/$runId", SearchPage),
  page("/campaigns", BriefPage),
  page("/linkedin", LinkedInPage),
  page("/triage", TriagePage),
  page("/jobs", JobsPage),
  page("/signals", SignalsPage),
  page("/reports", ReportsPage),
  page("/compliance", CompliancePage),
  page("/settings", SettingsPage),
  page("/onboarding", OnboardingPage),
  // web3's journey page is now the Journey section of the record's page.
  createRoute({
    getParentRoute: () => root,
    path: "/leads/$companyId/journey",
    beforeLoad: ({ params }) => {
      throw redirect({ to: "/leads/$companyId", params: { companyId: params.companyId }, hash: "journey" });
    },
  }),
  createRoute({
    getParentRoute: () => root,
    path: "/mailboxes",
    beforeLoad: () => {
      throw redirect({ to: "/settings", search: { tab: "mailboxes" } });
    },
  }),
]);

export const makeRouter = (slug: string) => createRouter({ routeTree, basepath: `/w/${encodeURIComponent(slug)}`, defaultPreload: "intent" });

declare module "@tanstack/react-router" {
  interface Register {
    router: ReturnType<typeof makeRouter>;
  }
}
