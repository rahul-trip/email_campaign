import { useEffect, type ReactNode } from "react";
import { ChooseWorkspace } from "../pages/getstarted/Choose";
import { CreateWorkspace } from "../pages/getstarted/Create";
import { WorkspaceDeleted } from "../pages/getstarted/Deleted";
import { GetStartedLoading } from "../pages/getstarted/Frame";
import { JoinWithCode } from "../pages/getstarted/Join";
import { Block } from "../ui/core";
import { go, inWorkspace, lastWorkspace, useMe, type Me } from "./session";

const signIn = () => go(`/sign-in?next=${encodeURIComponent(window.location.pathname + window.location.search)}`);

/** While the person is looked up: the shape of the app, never a line of text alone. */
export function Opening() {
  return (
    <div role="status" aria-label="Loading" className="min-h-screen bg-bg lg:grid lg:grid-cols-[248px_minmax(0,1fr)]">
      <div aria-hidden className="hidden space-y-3 border-r border-line bg-surface p-5 lg:block">
        {[0, 1, 2, 3, 4].map((i) => (
          <Block key={i} className="h-5" />
        ))}
      </div>
      <div aria-hidden className="space-y-4 p-6">
        <Block className="h-8 w-40" />
        <Block className="h-64" />
      </div>
    </div>
  );
}

/**
 * Where `/` opens without asking: the workspace this browser used last, or the person's one and
 * only workspace. Anyone else chooses (screen 70).
 */
function opensAt(me: Me): string | null {
  if (me.needs_new_workspace) return null;
  const last = lastWorkspace();
  if (last && me.workspaces.some((w) => w.slug === last)) return last;
  return me.workspaces.length === 1 && me.workspaces[0].role ? me.workspaces[0].slug : null;
}

/** `/`: open the last workspace (or the only one); otherwise choose. `/?choose=1` always chooses. */
export function Home() {
  const me = useMe();
  const choose = new URLSearchParams(window.location.search).has("choose");
  const target = me.data && !choose ? opensAt(me.data) : null;
  useEffect(() => {
    if (me.isError) signIn();
    else if (target) go(inWorkspace(target));
  }, [me.isError, target]);
  if (!me.data || target) return <Opening />;
  return <GetStarted page="choose" me={me.data} />;
}

export type GetStartedPage = "choose" | "new" | "join";

function GetStarted({ page, me }: { page: GetStartedPage; me: Me }): ReactNode {
  // A person whose workspace was deleted can neither create nor join: staff set up a new one.
  if (me.needs_new_workspace) return <WorkspaceDeleted me={me} />;
  if (page === "new") return <CreateWorkspace me={me} />;
  if (page === "join") return <JoinWithCode me={me} />;
  return <ChooseWorkspace me={me} />;
}

const TITLES: Record<GetStartedPage, string> = { choose: "Choose a workspace", new: "Create a workspace", join: "Join with a code" };

/** `/workspaces` (always Choose, never redirects), `/workspaces/new` and `/workspaces/join`. */
export function GetStartedApp({ page }: { page: GetStartedPage }) {
  const me = useMe();
  useEffect(() => {
    if (me.isError) signIn();
  }, [me.isError]);
  if (!me.data) return <GetStartedLoading title={TITLES[page]} />;
  return <GetStarted page={page} me={me.data} />;
}
