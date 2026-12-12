import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { lazy, StrictMode, Suspense, useEffect, useMemo } from "react";
import { createRoot } from "react-dom/client";
import { SIGNED_OUT, actIn } from "./api/client";
import { Opening } from "./app/Home";
import { SignIn } from "./app/SignIn";
import { CurrentContext, go, rememberWorkspace, useMe } from "./app/session";
import { modeOf } from "./mode/dictionary";
import { ModeProvider } from "./mode/ModeContext";
import { makeRouter } from "./router";
import { applyStoredTheme } from "./lib/theme";
import { registerServiceWorker } from "./lib/pwa";
import { Button, Empty } from "./ui/core";
import { ToastProvider } from "./ui/overlay";
import "./styles.css";

// One client per page load; a workspace switch loads the page again, so nothing cached for one
// workspace is ever shown in another.
const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, refetchOnWindowFocus: true } } });

applyStoredTheme();
registerServiceWorker();

// The staff console and the public pages are their own downloads: a person inside a workspace never
// fetches them.
const AdminApp = lazy(() => import("./admin/AdminApp").then((m) => ({ default: m.AdminApp })));
const PublicApp = lazy(() => import("./app/Public").then((m) => ({ default: m.PublicApp })));

const signIn = () => go(`/sign-in?next=${encodeURIComponent(window.location.pathname + window.location.search)}`);

function WorkspaceApp({ slug }: { slug: string }) {
  const me = useMe();
  const workspace = me.data?.workspaces.find((w) => w.slug === slug);
  const router = useMemo(() => makeRouter(slug), [slug]);
  useEffect(() => {
    window.addEventListener(SIGNED_OUT, signIn);
    return () => window.removeEventListener(SIGNED_OUT, signIn);
  }, []);
  useEffect(() => {
    if (me.isError) signIn();
  }, [me.isError]);
  useEffect(() => {
    if (workspace) {
      actIn(workspace.id);
      rememberWorkspace(slug);
    }
  }, [workspace, slug]);
  if (!me.data) return <Opening />;
  if (!workspace)
    return (
      <main className="flex min-h-screen items-center justify-center px-4">
        <Empty level="h1" title="You cannot open this workspace" action={<Button onClick={() => go("/workspaces")}>Back to my workspaces</Button>}>
          It may not exist, or you may not be a member of it.
        </Empty>
      </main>
    );
  return (
    <CurrentContext.Provider value={{ me: me.data, workspace }}>
      <ModeProvider mode={modeOf(workspace.kind)}>
        <RouterProvider router={router} />
      </ModeProvider>
    </CurrentContext.Provider>
  );
}

const inside = window.location.pathname.match(/^\/w\/([^/]+)/);
const path = window.location.pathname;
const view = /^\/sign-in\/?$/.test(path) ? <SignIn /> : inside ? <WorkspaceApp slug={decodeURIComponent(inside[1])} /> : /^\/admin(\/|$)/.test(path) ? <AdminApp /> : <PublicApp />;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <Suspense fallback={<Opening />}>{view}</Suspense>
      </ToastProvider>
    </QueryClientProvider>
  </StrictMode>,
);
