import { Check, ChevronsUpDown, Plus } from "lucide-react";
import { useCallback, useRef } from "react";
import { cx } from "../lib/cx";
import { DICTIONARY } from "../mode/dictionary";
import { initials, ModeTag, modeOfWorkspace, panelClass, useDismiss, type MenuProps } from "./menus";
import { go, inWorkspace, rememberWorkspace, useCurrent } from "./session";

/**
 * The workspace name with an up/down chevron: opens every workspace the person has, each with its mode badge,
 * a check on the open one, and a way to create or join another. Choosing one loads the page again in it, so
 * nothing cached for one workspace is ever shown in another.
 */
export function Switcher({ open, onOpen, compact, rail }: MenuProps & { compact?: boolean; /** The sidebar's icon rail: a square with the initials; the menu opens to the right. */ rail?: boolean }) {
  const { me, workspace } = useCurrent();
  const root = useRef<HTMLDivElement>(null);
  const close = useCallback(() => onOpen(false), [onOpen]);
  useDismiss(root, open, close);
  const choose = (slug: string) => {
    close();
    if (slug === workspace.slug) return;
    rememberWorkspace(slug);
    go(inWorkspace(slug));
  };
  return (
    <div ref={root} className="relative min-w-0">
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Workspace: ${workspace.name}. Switch workspace`}
        onClick={() => onOpen(!open)}
        className={cx(
          "relative flex min-w-0 items-center rounded-lg text-left hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary",
          rail ? "mx-auto size-10 justify-center bg-surface-2" : compact ? "min-h-10 gap-1 px-1.5" : "min-h-10 w-full justify-between gap-2 px-2 -mx-2",
        )}
      >
        {rail || compact ? (
          <>
            <span aria-hidden className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-surface-3 text-small font-semibold text-ink">{initials(workspace.name)}</span>
            {!rail && <ChevronsUpDown className="size-4 shrink-0 text-muted" aria-hidden />}
            {rail && <span aria-hidden className="absolute -top-0.5 -right-0.5 size-2 rounded-full bg-accent-mode ring-2 ring-bg" />}
            <span className="sr-only">{workspace.name}, {DICTIONARY[modeOfWorkspace(workspace)].name}</span>
          </>
        ) : (
          <>
            <span className="truncate text-heading font-semibold text-ink">{workspace.name}</span>
            <ChevronsUpDown className="size-4 shrink-0 text-muted" aria-hidden />
          </>
        )}
      </button>
      {open && (
        <div role="menu" aria-label="Your workspaces" className={cx(panelClass, rail ? "top-0 left-full ml-2 mt-0" : "left-0", "w-[min(22rem,calc(100vw-2rem))] p-1.5")}>
          {compact && <div className="truncate px-3 pt-2 text-body font-semibold text-ink">{workspace.name}</div>}
          <div className="px-3 pt-2 pb-1.5 text-label font-semibold tracking-wide text-muted uppercase">Your workspaces</div>
          <ul className="max-h-[min(20rem,60dvh)] overflow-y-auto">
            {me.workspaces.map((w) => {
              const current = w.slug === workspace.slug;
              return (
                <li key={w.id}>
                  <button
                    type="button"
                    role="menuitemradio"
                    aria-checked={current}
                    onClick={() => choose(w.slug)}
                    className={cx("flex min-h-12 w-full items-center gap-2.5 rounded-lg px-3 text-left hover:bg-surface-2", current && "bg-surface-2")}
                  >
                    <span className="min-w-0 truncate text-body text-ink">{w.name}</span>
                    <ModeTag mode={modeOfWorkspace(w)} />
                    <span className="shrink-0 text-label text-muted">{w.role ?? "view only"}</span>
                    <span className="ml-auto flex w-5 shrink-0 justify-end">{current && <Check className="size-4 text-ink" aria-label="Open now" />}</span>
                  </button>
                </li>
              );
            })}
          </ul>
          <div className="mt-1.5 border-t border-line pt-1.5">
            <button
              type="button"
              role="menuitem"
              onClick={() => {
                close();
                go("/workspaces");
              }}
              className="flex min-h-11 w-full items-center gap-2.5 rounded-lg border border-primary-line px-3 text-left text-body font-medium text-primary-on-soft hover:bg-primary-soft"
            >
              <Plus className="size-4" aria-hidden />
              Create or join a workspace
            </button>
            <p className="px-3 pt-2 pb-1.5 text-small text-muted">Each workspace keeps its own companies and mailboxes.</p>
          </div>
        </div>
      )}
    </div>
  );
}
