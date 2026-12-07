/**
 * The frame of the Get started pages (outside any workspace, screens 70-73): a top bar with the
 * logo, the Admin console link for staff and the person's avatar with Sign out; no sidebar and no
 * mode strip, because no workspace is open. Also the workspace-kind badge both screens draw.
 */
import { useMutation } from "@tanstack/react-query";
import { ArrowLeft, LogOut, Shield } from "lucide-react";
import type { ReactNode } from "react";
import { client } from "../../api/client";
import { go, type Me } from "../../app/session";
import { cx } from "../../lib/cx";
import { Block } from "../../ui/core";
import { usePageTitle, Wordmark } from "../public/shared";

export type Kind = "seller" | "job_seeker";

const initials = (name: string) =>
  name
    .split(/[\s@.]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("") || "?";

export function useSignOut() {
  return useMutation({ mutationFn: () => client.POST("/api/auth/logout"), onSuccess: () => go("/sign-in") });
}

function Avatar({ me }: { me: Me }) {
  const signOut = useSignOut();
  const name = me.user.name || me.user.email;
  return (
    <details className="relative">
      <summary
        aria-label={`Account: ${name}`}
        className="flex size-9 cursor-pointer list-none items-center justify-center rounded-full bg-primary text-label font-semibold text-primary-ink hover:bg-primary-hover"
      >
        {initials(name)}
      </summary>
      <div className="absolute right-0 z-40 mt-2 w-60 rounded-xl border border-line bg-surface p-1 shadow-2">
        <div className="px-3 py-2">
          <div className="truncate text-body font-semibold text-ink">{name}</div>
          <div className="truncate text-small text-muted">{me.user.email}</div>
        </div>
        <button
          type="button"
          onClick={() => signOut.mutate()}
          disabled={signOut.isPending}
          className="flex min-h-10 w-full items-center gap-2 rounded-lg px-3 text-left text-body text-ink-2 hover:bg-surface-2 disabled:opacity-50"
        >
          <LogOut className="size-4" aria-hidden />
          {signOut.isPending ? "Signing out…" : "Sign out"}
        </button>
      </div>
    </details>
  );
}

/** The page: top bar, a centred column, and the quiet footer the screens show. */
export function GetStartedFrame({ me, title, width = "narrow", footer = true, children }: { me: Me | null; title: string; width?: "narrow" | "medium" | "wide"; footer?: boolean; children: ReactNode }) {
  usePageTitle(title);
  return (
    <div className="flex min-h-screen flex-col bg-bg">
      <header className="flex items-center justify-between gap-3 border-b border-line bg-bg px-4 py-3 sm:px-7">
        <a href="/workspaces" className="inline-flex min-h-11 items-center rounded-lg" aria-label="Outbound, your workspaces">
          <Wordmark size={28} />
        </a>
        {me && (
          <div className="flex items-center gap-4">
            {me.user.platform_role && (
              <a href="/admin" className="inline-flex min-h-10 items-center gap-2 rounded-lg px-2 text-body text-ink-2 hover:bg-surface-2 hover:text-ink">
                <Shield className="size-4 text-primary" aria-hidden />
                Admin console
              </a>
            )}
            <Avatar me={me} />
          </div>
        )}
      </header>
      <main className={cx("mx-auto w-full flex-1 px-4 pt-12 pb-16 sm:pt-20", width === "wide" ? "max-w-[1408px] sm:px-8" : width === "medium" ? "max-w-[866px]" : "max-w-[744px]")}>{children}</main>
      {footer && (
        <footer className="border-t border-line py-5 text-center text-body font-semibold text-ink-2">Outbound</footer>
      )}
    </div>
  );
}

/** While /api/auth/me answers: the shape of the page, never a line of text alone. */
export function GetStartedLoading({ title }: { title: string }) {
  return (
    <GetStartedFrame me={null} title={title} footer={false}>
      <div role="status" aria-label="Loading" className="space-y-4">
        <Block className="h-9 w-64" />
        <Block className="h-5 w-full max-w-lg" />
        <Block className="h-48" />
        <div className="grid gap-4 sm:grid-cols-2">
          <Block className="h-56" />
          <Block className="h-56" />
        </div>
      </div>
    </GetStartedFrame>
  );
}

/**
 * The mode badge for a workspace not yet open. Customer Search: a primary fill with a dot. Job
 * Search: surface fill, a 1px teal border and a teal dot; the word stays in ink (teal text on paper
 * is under 4.5:1). The teal comes from the mode accent token, set on this badge alone.
 */
export function KindBadge({ kind }: { kind: Kind }) {
  if (kind === "job_seeker")
    return (
      <span className="inline-flex min-h-6 shrink-0 items-center gap-1.5 rounded-full border border-accent-mode bg-surface px-2.5 text-label font-semibold whitespace-nowrap text-ink [--color-accent-mode:var(--teal)]">
        <span aria-hidden className="size-1.5 rounded-full bg-accent-mode" />
        Job Search
      </span>
    );
  return (
    <span className="inline-flex min-h-6 shrink-0 items-center gap-1.5 rounded-full bg-primary px-2.5 text-label font-semibold whitespace-nowrap text-primary-ink">
      <span aria-hidden className="size-1.5 rounded-full bg-primary-ink" />
      Customer Search
    </span>
  );
}

export function BackToWorkspaces() {
  return (
    <a href="/workspaces" className="inline-flex min-h-10 items-center gap-2 rounded-lg text-body font-medium text-primary hover:underline">
      <ArrowLeft className="size-4" aria-hidden />
      Back to your workspaces
    </a>
  );
}

/** A label and value row, as in the waiting and sent cards. */
export function DetailRows({ rows }: { rows: { label: string; value: ReactNode }[] }) {
  return (
    <dl className="divide-y divide-line border-y border-line">
      {rows.map((r) => (
        <div key={r.label} className="flex items-center justify-between gap-4 py-3">
          <dt className="text-body text-ink-2">{r.label}</dt>
          <dd className="tnum flex items-center gap-2 text-right text-body font-medium text-ink">{r.value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** A short date and time, the way the screens write it: "7 Dec, 10:42". */
export const shortWhen = (iso: string) => {
  const d = new Date(iso);
  return `${d.toLocaleDateString(undefined, { day: "numeric", month: "short" })}, ${d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}`;
};
