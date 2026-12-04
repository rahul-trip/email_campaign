/** The platform's own console (/admin): a separate shell so staff never mistake it for a
 * customer's workspace. Only platform admins and the alpha's superadmin get in. */
import { Outlet, RouterProvider, createRootRoute, createRoute, createRouter, lazyRouteComponent } from "@tanstack/react-router";
import { ArrowLeft, ClipboardList, Database, KeyRound, LayoutDashboard, LogOut, Settings, ShieldCheck, SlidersHorizontal, Users, UserCog } from "lucide-react";
import { LogoMark } from "../ui/Logo";
import { useMemo, useEffect } from "react";
import { useMutation } from "@tanstack/react-query";
import { SIGNED_OUT, actIn, client } from "../api/client";
import { go, useMe } from "../app/session";
import { Button, Empty } from "../ui/compat";
import { A as Link } from "./nav";
import { NotificationBell } from "../app/Bell";

const NAV = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/customers", label: "Customers", icon: Users },
  { to: "/users", label: "Users", icon: UserCog },
  { to: "/plans", label: "Plans", icon: SlidersHorizontal },
  { to: "/settings", label: "Settings", icon: Settings },
  { to: "/vendors", label: "Vendors & keys", icon: KeyRound },
  { to: "/directory", label: "Lead directory", icon: Database },
  { to: "/audit", label: "Audit log", icon: ClipboardList },
] as const;

function Layout() {
  const me = useMe();
  const signOut = useMutation({ mutationFn: () => client.POST("/api/auth/logout"), onSuccess: () => go("/sign-in") });
  const staff = me.data?.user.platform_role;
  return (
    <div className="min-h-screen">
      <div className="fixed inset-x-0 top-0 z-40">
        <div className="flex h-7 items-center justify-center gap-2 bg-gradient-to-r from-staff-deep via-staff to-staff-deep text-label font-bold uppercase tracking-widest text-on-fill" role="status">
          <ShieldCheck size={13} aria-hidden /> Admin console · platform staff
          <span className="hidden font-normal normal-case tracking-normal opacity-90 sm:inline">— you are changing customers' accounts</span>
        </div>
        <header className="glass flex h-12 items-center gap-3 border-b border-line px-4">
          <Link to="/" className="flex items-center gap-2">
            <LogoMark size={28} />
            <span className="text-heading font-bold tracking-tight">Outbound</span>
          </Link>
          <div className="ml-auto flex items-center gap-3 text-body">
            <NotificationBell />
            <span className="hidden text-muted sm:inline">
              {me.data?.user.email} · {staff}
            </span>
            <a href="/" className="flex items-center gap-1 rounded-lg px-2 py-1.5 text-muted hover:bg-surface-2 hover:text-ink">
              <ArrowLeft size={15} aria-hidden /> Back to app
            </a>
            <button type="button" onClick={() => signOut.mutate()} className="flex items-center gap-1 rounded-lg px-2 py-1.5 text-muted hover:bg-surface-2 hover:text-ink">
              <LogOut size={15} aria-hidden /> <span className="hidden md:inline">Sign out</span>
            </button>
          </div>
        </header>
      </div>
      <aside className="fixed bottom-0 left-0 top-[76px] hidden w-52 overflow-y-auto border-r border-line bg-surface lg:block">
        <nav aria-label="Admin" className="flex flex-col gap-0.5 px-2 py-3">
          {NAV.map(({ to, label, icon: Icon }) => (
            <Link
              key={to}
              to={to}
              activeOptions={{ exact: to === "/" }}
              className="relative flex items-center gap-2 rounded-lg px-3 py-1.5 text-body text-muted hover:bg-surface-2 hover:text-ink"
              activeProps={{ className: "bg-primary-soft font-semibold !text-primary-on-soft hover:bg-primary-soft before:absolute before:inset-y-1.5 before:left-0 before:w-[3px] before:rounded-full before:bg-primary" }}
            >
              <Icon size={17} aria-hidden /> {label}
            </Link>
          ))}
        </nav>
      </aside>
      <nav aria-label="Admin sections" className="fixed inset-x-0 top-[76px] z-30 flex gap-1 overflow-x-auto border-b border-line bg-surface px-2 py-1 lg:hidden">
        {NAV.map(({ to, label }) => (
          <Link key={to} to={to} activeOptions={{ exact: to === "/" }} className="inline-flex min-h-11 shrink-0 items-center rounded-lg px-3 text-body text-muted" activeProps={{ className: "bg-primary-soft font-semibold !text-primary-on-soft shadow-[inset_0_-2px_0_var(--primary)]" }}>
            {label}
          </Link>
        ))}
      </nav>
      <main id="main" className="px-4 pb-12 pt-[144px] sm:px-6 lg:ml-52 lg:pt-[92px]">
        <div className="mx-auto max-w-[1280px]">
          <Outlet />
        </div>
      </main>
    </div>
  );
}

const root = createRootRoute({
  component: Layout,
  notFoundComponent: () => (
    <Empty title="This admin page does not exist">
      <Link to="/" className="font-semibold text-primary underline">
        Back to the overview
      </Link>
    </Empty>
  ),
});

const lazy = (load: () => Promise<Record<string, unknown>>, name: string) => lazyRouteComponent(load as () => Promise<Record<string, () => React.JSX.Element>>, name);
const page = (path: string, component: ReturnType<typeof lazy>) => createRoute({ getParentRoute: () => root, path, component });

const tree = root.addChildren([
  page("/", lazy(() => import("./Overview"), "OverviewPage")),
  page("/customers", lazy(() => import("./Customers"), "CustomersPage")),
  page("/customers/$id", lazy(() => import("./Customer"), "CustomerPage")),
  page("/users", lazy(() => import("./Users"), "UsersPage")),
  page("/plans", lazy(() => import("./Plans"), "PlansPage")),
  page("/settings", lazy(() => import("./AdminSettings"), "AdminSettingsPage")),
  page("/directory", lazy(() => import("./Directory"), "DirectoryPage")),
  page("/vendors", lazy(() => import("./Vendors"), "VendorsPage")),
  page("/audit", lazy(() => import("./Audit"), "AuditPage")),
]);

const makeRouter = () => createRouter({ routeTree: tree, basepath: "/admin", defaultPreload: "intent" });

export function AdminApp() {
  const me = useMe();
  const router = useMemo(makeRouter, []);
  actIn(null); // the console is not inside a workspace
  useEffect(() => {
    const out = () => go(`/sign-in?next=${encodeURIComponent("/admin")}`);
    window.addEventListener(SIGNED_OUT, out);
    return () => window.removeEventListener(SIGNED_OUT, out);
  }, []);
  useEffect(() => {
    if (me.isError) go(`/sign-in?next=${encodeURIComponent(window.location.pathname)}`);
  }, [me.isError]);
  if (!me.data) return <div role="status" className="flex min-h-screen items-center justify-center text-muted">Loading…</div>;
  if (!me.data.user.platform_role)
    return (
      <main className="flex min-h-screen items-center justify-center px-4">
        <Empty title="This is for the platform's own team" action={<Button variant="secondary" onClick={() => go("/")}>Back to the app</Button>}>
          Your account is not platform staff.
        </Empty>
      </main>
    );
  return <RouterProvider router={router as never} />;
}
