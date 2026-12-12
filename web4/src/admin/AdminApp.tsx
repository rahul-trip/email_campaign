/**
 * The platform's own console (/admin): a separate frame with a violet staff strip, so staff never
 * mistake it for a customer's workspace. Only platform staff get in. It has its own small router
 * (basepath /admin) because main.tsx renders it outside any workspace.
 */
import { clearCaches } from "../lib/pwa";
import { useMutation } from "@tanstack/react-query";
import { Outlet, RouterProvider, createRootRoute, createRoute, createRouter, useRouterState } from "@tanstack/react-router";
import { Activity, ArrowLeft, BarChart3, Bot, ClipboardList, Database, Ellipsis, KeyRound, LayoutDashboard, LogOut, Megaphone, Settings, ShieldCheck, SlidersHorizontal, UserCog, Users } from "lucide-react";
import { Suspense, lazy, useEffect, useMemo, useState } from "react";
import { SIGNED_OUT, actIn, client } from "../api/client";
import { Bell } from "../app/Bell";
import { go, useMe } from "../app/session";
import { Button, Empty } from "../ui/core";
import { LogoMark } from "../ui/Logo";
import { Sheet } from "../ui/phone";
import { cx } from "../lib/cx";
import { NoticeBoardPage, useBoardCounts } from "./board/Board";
import { ActivityPage } from "./activity/ActivityPage";
import { AdminSettingsPage } from "./AdminSettings";
import { AuditPage } from "./Audit";
import { CustomerPage } from "./Customer";
import { CustomersPage } from "./Customers";
import { DirectoryPage } from "./Directory";
import { useStaff } from "./kit";
import { ModelsPage } from "./Models";
import { A } from "./nav";
import { OverviewPage } from "./Overview";
import { PlansPage } from "./Plans";
import { UsersPage } from "./Users";
import { VendorsPage } from "./Vendors";

const AnalyticsPage = lazy(() => import("./analytics/Analytics")); // charts: loaded only on this page
const AnalyticsRoute = () => (
  <Suspense fallback={<div role="status" className="text-body text-muted">Loading the charts…</div>}>
    <AnalyticsPage />
  </Suspense>
);

const GROUPS = [
  {
    label: "Operate",
    items: [
      { to: "/", label: "Overview", icon: LayoutDashboard },
      { to: "/board", label: "Notice board", icon: Megaphone },
      { to: "/customers", label: "Customers", icon: Users },
      { to: "/users", label: "Users", icon: UserCog },
      { to: "/analytics", label: "Analytics", icon: BarChart3 },
    ],
  },
  {
    label: "Platform",
    items: [
      { to: "/plans", label: "Plans", icon: SlidersHorizontal },
      { to: "/models", label: "AI models", icon: Bot },
      { to: "/vendors", label: "Vendors and keys", icon: KeyRound },
      { to: "/directory", label: "Directory", icon: Database },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
  {
    label: "Records",
    items: [
      { to: "/activity", label: "Activity", icon: Activity },
      { to: "/audit", label: "Audit log", icon: ClipboardList },
    ],
  },
] as const;

const linkBase = "relative flex min-h-9 items-center gap-2 rounded-lg px-3 text-body text-muted transition-colors duration-150 hover:bg-surface-2 hover:text-ink";
const linkActive = "bg-primary-soft font-semibold !text-primary-on-soft hover:bg-primary-soft before:absolute before:inset-y-1.5 before:left-0 before:w-[3px] before:rounded-full before:bg-primary";

function Layout() {
  const { me, role } = useStaff();
  const signOut = useMutation({ mutationFn: () => client.POST("/api/auth/logout"), onSuccess: () => { void clearCaches(); go("/sign-in"); } });
  const groups = GROUPS.map((g) => ({ label: g.label, items: g.items as readonly { to: string; label: string; icon: typeof Users }[] })).filter((g) => g.items.length);
    const [bell, setBell] = useState(false);
  const counts = useBoardCounts();
  const waiting = (counts.data?.people_waiting ?? 0) + (counts.data?.platform_open ?? 0);
  return (
    <div className="min-h-screen bg-bg">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:rounded-lg focus:bg-surface focus:px-3 focus:py-2 focus:text-body focus:font-semibold focus:text-ink focus:shadow-3">Skip to the page</a>
      <div className="fixed inset-x-0 top-0 z-40">
        <div className="flex h-7 items-center justify-center gap-2 bg-staff text-label font-semibold text-on-fill" role="status">
          <ShieldCheck className="size-3.5" aria-hidden /> Admin console · platform staff
          <span className="hidden font-normal sm:inline">You are changing customers&rsquo; accounts</span>
        </div>
        <header className="flex h-12 items-center gap-3 border-b border-line bg-surface px-4">
          <A to="/" className="flex min-h-8 items-center gap-2 rounded-lg text-heading font-semibold tracking-tight text-ink">
            <LogoMark size={24} />
            Outbound <span className="text-small font-normal text-muted">Admin</span>
          </A>
          <div className="ml-auto flex items-center gap-2 text-body">
            <span className="hidden text-small text-muted sm:inline">
              {me?.user.email} · {role}
            </span>
            <Bell open={bell} onOpen={setBell} />
            <a href="/" className="hidden min-h-8 items-center sm:inline-flex gap-1 rounded-lg px-2 text-small text-ink-2 hover:bg-surface-2 hover:text-ink">
              <ArrowLeft className="size-4" aria-hidden /> Back to app
            </a>
            <button type="button" onClick={() => signOut.mutate()} className="hidden min-h-8 items-center sm:inline-flex gap-1 rounded-lg px-2 text-small text-ink-2 hover:bg-surface-2 hover:text-ink active:bg-surface-3">
              <LogOut className="size-4" aria-hidden /> <span className="hidden md:inline">Sign out</span>
            </button>
          </div>
        </header>
      </div>
      <aside className="fixed top-[76px] bottom-0 left-0 hidden w-56 overflow-y-auto border-r border-line bg-surface lg:block">
        <nav aria-label="Admin" className="flex flex-col gap-4 px-2 py-4">
          {groups.map((g) => (
            <div key={g.label} className="flex flex-col gap-0.5">
              <div className="px-3 pb-1 text-label font-semibold tracking-wide text-muted uppercase">{g.label}</div>
              {g.items.map(({ to, label, icon: Icon }) => (
                <A key={to} to={to} activeOptions={{ exact: to === "/" }} className={linkBase} activeProps={{ className: linkActive }}>
                  <Icon className="size-4" aria-hidden /> {label}
                  {to === "/board" && waiting > 0 && (
                    <span className="tnum ml-auto rounded-full bg-primary px-1.5 text-label font-semibold text-primary-ink" aria-label={`${waiting} open`}>
                      {waiting}
                    </span>
                  )}
                </A>
              ))}
            </div>
          ))}
        </nav>
      </aside>
      <PhoneTabs groups={groups} waiting={waiting} onSignOut={() => signOut.mutate()} />
      <main id="main" tabIndex={-1} className="px-4 pt-[100px] pb-28 sm:px-6 lg:ml-56 lg:pb-12">
        <div className="mx-auto max-w-[1280px]">
          <Outlet />
        </div>
      </main>
    </div>
  );
}

type NavGroup = { label: string; items: readonly { to: string; label: string; icon: typeof Users }[] };

/** The four pages staff open most sit in a bottom bar, as in a workspace; the rest are under More. */
const TABS = ["/", "/board", "/customers", "/users"];
const TAB_NAMES: Record<string, string> = { "/board": "Board" };
const tabClass = "relative flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 text-label font-semibold text-muted aria-[current=page]:text-ink";
const here = (path: string, to: string) => (to === "/" ? path === "/" : path === to || path.startsWith(`${to}/`));

/** Below the desktop width: a bottom tab bar and a More sheet, the same pattern as a workspace on a phone. */
function PhoneTabs({ groups, waiting, onSignOut }: { groups: NavGroup[]; waiting: number; onSignOut: () => void }) {
  const [open, setOpen] = useState(false);
  const raw = useRouterState({ select: (s) => s.location.pathname });
  const path = raw.replace(/^\/admin(?=\/|$)/, "") || "/";
  const all = groups.flatMap((g) => g.items);
  const tabs = TABS.map((to) => all.find((i) => i.to === to)!).filter(Boolean);
  const rest = groups.map((g) => ({ ...g, items: g.items.filter((i) => !TABS.includes(i.to)) })).filter((g) => g.items.length);
  const inMore = !TABS.some((to) => here(path, to));
  useEffect(() => setOpen(false), [path]); // a link in the sheet was followed
  return (
    <>
      <nav aria-label="Admin" className="fixed inset-x-0 bottom-0 z-40 flex border-t border-line bg-surface pb-[env(safe-area-inset-bottom)] lg:hidden">
        {tabs.map(({ to, label, icon: Icon }) => (
          <A key={to} to={to} activeOptions={{ exact: to === "/" }} className={tabClass}>
            {here(path, to) && <span aria-hidden className="absolute inset-x-4 top-0 h-[3px] rounded-b-full bg-primary" />}
            <span className="relative">
              <Icon className="size-5" aria-hidden />
              {to === "/board" && waiting > 0 && (
                <span className="tnum absolute -top-1.5 left-3 min-w-4 rounded-full bg-primary px-1 text-center text-label leading-4 text-primary-ink">
                  <span aria-hidden>{waiting > 99 ? "99+" : waiting}</span>
                  <span className="sr-only">{waiting} open</span>
                </span>
              )}
            </span>
            {TAB_NAMES[to] ? (
              <>
                <span aria-hidden>{TAB_NAMES[to]}</span>
                <span className="sr-only">{label}</span>
              </>
            ) : (
              label
            )}
          </A>
        ))}
        <button type="button" aria-haspopup="dialog" aria-expanded={open} onClick={() => setOpen(true)} className={cx(tabClass, inMore && "text-ink")}>
          {inMore && <span aria-hidden className="absolute inset-x-4 top-0 h-[3px] rounded-b-full bg-primary" />}
          <Ellipsis className="size-5" aria-hidden />
          More
        </button>
      </nav>
      <Sheet open={open} title="More" onClose={() => setOpen(false)}>
        <div className="space-y-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
          {rest.map((g) => (
            <div key={g.label} role="group" aria-label={g.label}>
              <div className="px-3 pt-1 pb-1 text-label font-semibold tracking-wide text-muted uppercase">{g.label}</div>
              <ul>
                {g.items.map(({ to, label, icon: Icon }) => (
                  <li key={to}>
                    <A to={to} className={cx(linkBase, "min-h-11 gap-3 font-medium")} activeProps={{ className: linkActive }}>
                      <Icon className="size-4.5 shrink-0" aria-hidden /> {label}
                    </A>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          <div className="space-y-0.5 border-t border-line pt-3 sm:hidden">
            <a href="/" className={cx(linkBase, "min-h-11 gap-3 font-medium")}>
              <ArrowLeft className="size-4.5" aria-hidden /> Back to app
            </a>
            <button type="button" onClick={onSignOut} className={cx(linkBase, "min-h-11 w-full gap-3 font-medium")}>
              <LogOut className="size-4.5" aria-hidden /> Sign out
            </button>
          </div>
        </div>
      </Sheet>
    </>
  );
}

const root = createRootRoute({
  component: Layout,
  notFoundComponent: () => (
    <Empty
      title="This admin page does not exist"
      action={
        <A to="/" className="font-semibold text-primary underline">
          Back to the overview
        </A>
      }
    />
  ),
});

// Loose search params, as in the workspace router: each page reads its own with `useParam`.
const page = (path: string, component: () => React.JSX.Element) => createRoute({ getParentRoute: () => root, path, component, validateSearch: (s: Record<string, unknown>) => s });

const tree = root.addChildren([
  page("/", OverviewPage),
  page("/board", NoticeBoardPage),
  page("/customers", CustomersPage),
  page("/customers/$id", CustomerPage),
  page("/users", UsersPage),
  page("/analytics", AnalyticsRoute),
  page("/plans", PlansPage),
  page("/models", ModelsPage),
  page("/vendors", VendorsPage),
  page("/directory", DirectoryPage),
  page("/activity", ActivityPage),
  page("/audit", AuditPage),
  page("/settings", AdminSettingsPage),
]);

const makeRouter = () => createRouter({ routeTree: tree, basepath: "/admin", defaultPreload: "intent" });

export function AdminApp() {
  const me = useMe();
  const router = useMemo(makeRouter, []);
  useEffect(() => {
    actIn(null); // the console is not inside a workspace
    const out = () => go(`/sign-in?next=${encodeURIComponent("/admin")}`);
    window.addEventListener(SIGNED_OUT, out);
    return () => window.removeEventListener(SIGNED_OUT, out);
  }, []);
  useEffect(() => {
    if (me.isError) go(`/sign-in?next=${encodeURIComponent(window.location.pathname)}`);
  }, [me.isError]);
  if (!me.data)
    return (
      <div role="status" className="flex min-h-screen items-center justify-center text-body text-muted">
        Opening the console…
      </div>
    );
  if (!me.data.user.platform_role)
    return (
      <main className="flex min-h-screen items-center justify-center px-4">
        <Empty
          level="h1"
          title="This is for the platform's own team"
          action={
            <Button variant="secondary" onClick={() => go("/")}>
              Back to the app
            </Button>
          }
        >
          Your account is not platform staff.
        </Empty>
      </main>
    );
  return <RouterProvider router={router as never} />;
}
