import { MutationCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode, useEffect, useLayoutEffect, useMemo } from "react";
import { createRoot } from "react-dom/client";
import { SIGNED_OUT, actIn } from "./api/client";
import { AdminApp } from "./admin/AdminApp";
import { PublicApp } from "./app/Public";
import { CurrentContext, go, inWorkspace, isViewing, rememberWorkspace, useMe } from "./app/session";
import { Button, Empty } from "./ui/core";
import { ToastProvider } from "./ui/overlay";
import { applyStoredTheme } from "./lib/theme";
import { makeRouter } from "./router";
import "./styles.css";

// One client per page load. Switching workspace loads the page again, so nothing cached for one
// workspace is ever shown in another.
const queryClient: QueryClient = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
  // Any save may finish a setup step or use a credit, so both are read again after every one.
  mutationCache: new MutationCache({
    onSuccess: () => {
      for (const key of ["setup", "usage"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  }),
});

// Read by the frame and by the page under it as they mount, a moment apart: one request serves both.
// A save still reads them again at once (it invalidates them).
for (const key of ["setup", "sender", "workspace-settings"]) queryClient.setQueryDefaults([key], { staleTime: 10_000 });

applyStoredTheme();

/** While the person is looked up: the shape of the app (side bar, top bar, a page), never a line of text alone. */
function Opening() {
  return (
    <div role="status" aria-label="Loading" className="min-h-screen bg-bg">
      <div aria-hidden className="fixed inset-y-0 left-0 hidden w-[264px] space-y-3 border-r border-line bg-surface p-5 lg:block">
        {[60, 90, 75, 80, 70, 85].map((w, i) => (
          <div key={i} className="shimmer h-5 rounded-md" style={{ width: `${w}%` }} />
        ))}
      </div>
      <div aria-hidden className="h-16 border-b border-line lg:ml-[264px]" />
      <div aria-hidden className="space-y-4 px-4 pt-6 sm:px-6 lg:ml-[264px] lg:px-8">
        <div className="shimmer h-8 w-40 rounded-md" />
        <div className="shimmer h-14 rounded-card" />
        <div className="shimmer h-4 w-64 rounded-md" />
      </div>
    </div>
  );
}

const inside = window.location.pathname.match(/^\/w\/([^/]+)/);
const inAdmin = /^\/admin(\/|$)/.test(window.location.pathname);
const signIn = () => go(`/sign-in?next=${encodeURIComponent(window.location.pathname + window.location.search)}`);

/** A workspace's pages: who is signed in, may they open this workspace, then its router. */
function WorkspaceApp({ slug }: { slug: string }) {
  const me = useMe();
  const workspace = me.data?.workspaces.find((w) => w.slug === slug);
  const router = useMemo(() => makeRouter(slug), [slug]);
  useEffect(() => {
    window.addEventListener(SIGNED_OUT, signIn);
    return () => window.removeEventListener(SIGNED_OUT, signIn);
  }, []);
  // The style sheet reads the kind: a job seeker's screens have their own text sizes.
  const kind = workspace?.kind;
  useLayoutEffect(() => {
    if (kind === "job_seeker") document.documentElement.dataset.kind = kind;
    else delete document.documentElement.dataset.kind;
  }, [kind]);
  useEffect(() => {
    if (me.isError) signIn();
  }, [me.isError]);
  if (!me.data) return <Opening />;
  if (!workspace)
    return (
      <main className="flex min-h-screen items-center justify-center px-4">
        <Empty
          title="You cannot open this workspace"
          action={
            <Button
              variant="secondary"
              onClick={() => {
                rememberWorkspace(null);
                go("/");
              }}
            >
              Go to your workspaces
            </Button>
          }
        >
          You are not a member of it, or it no longer exists. Ask one of its admins for an invitation.
        </Empty>
      </main>
    );
  actIn(workspace.id);
  if (!isViewing(workspace)) rememberWorkspace(workspace.slug);
  return (
    <CurrentContext.Provider value={{ me: me.data, workspace }}>
      <RouterProvider router={router} />
    </CurrentContext.Provider>
  );
}

// `/w/{slug}` without a trailing path still opens the dashboard.
if (inside && window.location.pathname === `/w/${inside[1]}`) window.history.replaceState(null, "", inWorkspace(decodeURIComponent(inside[1]!)));

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ToastProvider>{inside ? <WorkspaceApp slug={decodeURIComponent(inside[1]!)} /> : inAdmin ? <AdminApp /> : <PublicApp />}</ToastProvider>
    </QueryClientProvider>
  </StrictMode>,
);

