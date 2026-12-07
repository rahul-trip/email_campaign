/**
 * Screen 70, Choose a workspace: the person's workspaces (a click opens one with a full load and
 * remembers it for `/`), then two ways to get another: create one, or join one with a code.
 * A person with no workspace sees only the two cards.
 */
import { ChevronRight, KeyRound, SquarePlus } from "lucide-react";
import type { ReactNode } from "react";
import { inWorkspace, rememberWorkspace, type Me, type MyWorkspace } from "../../app/session";
import { buttonClass } from "../../ui/core";
import { ASK_FOR_INVITATION } from "../public/shared";
import { GetStartedFrame, KindBadge } from "./Frame";

const ROLE = { admin: "Admin", member: "Member" } as const;

function roleOf(w: MyWorkspace): string {
  return w.role ? ROLE[w.role] : "View only";
}

/** A status other than active, in plain words (a paused or suspended workspace still opens). */
function statusNote(status: string): string | null {
  if (!status || status === "active") return null;
  return status.charAt(0).toUpperCase() + status.slice(1).replaceAll("_", " ");
}

function WorkspaceRow({ w }: { w: MyWorkspace }) {
  const note = statusNote(w.status);
  return (
    <li>
      <a
        href={inWorkspace(w.slug)}
        onClick={() => {
          if (w.role) rememberWorkspace(w.slug);
        }}
        className="flex items-center gap-4 px-6 py-4 transition-colors duration-150 hover:bg-surface-2 focus-visible:bg-surface-2 active:bg-surface-3"
      >
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="text-heading font-semibold text-ink">{w.name}</span>
            <KindBadge kind={w.kind ?? "seller"} />
          </span>
          <span className="mt-0.5 block text-body text-ink-2">
            {roleOf(w)}
            {note && ` · ${note}`}
          </span>
        </span>
        <ChevronRight className="size-5 shrink-0 text-ink-2" aria-hidden />
      </a>
    </li>
  );
}

function Way({ icon, title, children, action }: { icon: ReactNode; title: string; children: ReactNode; action: ReactNode }) {
  return (
    <section className="card flex flex-col p-7">
      <div className="text-ink">{icon}</div>
      <h2 className="mt-5 text-title font-semibold text-ink">{title}</h2>
      <p className="mt-2 flex-1 text-body-lg text-ink-2">{children}</p>
      <div className="mt-6">{action}</div>
    </section>
  );
}

export function ChooseWorkspace({ me }: { me: Me }) {
  const none = me.workspaces.length === 0;
  return (
    <GetStartedFrame me={me} title={none ? "Get started" : "Choose a workspace"} footer={false}>
      <h1 className="text-page font-semibold text-ink">{none ? "Get started" : "Choose a workspace"}</h1>
      <p className="mt-3 text-body-lg text-ink-2">
        Signed in as {me.user.email}.{" "}
        {none
          ? "You're not in a workspace yet. Start your own, or join your team's with a code."
          : "Each workspace is either a job search or a customer search, and keeps its own companies, people and mailboxes."}
      </p>

      {!none && (
        <ul aria-label="Your workspaces" className="mt-8 divide-y divide-line overflow-hidden rounded-card border border-line-strong bg-surface">
          {me.workspaces.map((w) => (
            <WorkspaceRow key={w.id} w={w} />
          ))}
        </ul>
      )}

      <div className="mt-7 grid gap-5 sm:grid-cols-2">
        <Way
          icon={<SquarePlus className="size-6" aria-hidden />}
          title="Create a workspace"
          action={
            <a href="/workspaces/new" className={buttonClass("primary", "md", "w-full")}>
              Create a workspace
            </a>
          }
        >
          Start a new job search or customer search. You choose the kind once.
        </Way>
        <Way
          icon={<KeyRound className="size-6" aria-hidden />}
          title="Join with a code"
          action={
            <a href="/workspaces/join" className={buttonClass("secondary", "md", "w-full")}>
              Enter a code
            </a>
          }
        >
          An admin of an existing workspace gives you a join code.
        </Way>
      </div>

      <p className="mx-auto mt-10 text-center text-body text-ink-2">
        Accounts are invite-only. Need help?{" "}
        <a href={ASK_FOR_INVITATION} className="font-medium text-primary underline-offset-2 hover:underline">
          Write to us
        </a>
        .
      </p>
    </GetStartedFrame>
  );
}
