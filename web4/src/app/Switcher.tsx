import { Check, ChevronsUpDown, Plus } from "lucide-react";
import { useCallback, useRef } from "react";
import { cx } from "../lib/cx";
import { ModeTag, modeOfWorkspace, panelClass, useDismiss, type MenuProps } from "./menus";
import { go, inWorkspace, rememberWorkspace, useCurrent } from "./session";

/**
 * The workspace name with an up/down chevron: opens every workspace the person has, each with its mode badge,
 * a check on the open one, and a way to create or join another. Choosing one loads the page again in it, so
 * nothing cached for one workspace is ever shown in another.
 */
export function Switcher({ open, onOpen, compact }: MenuProps & { compact?: boolean }) {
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
          "flex w-full min-w-0 items-center justify-between gap-2 rounded-lg text-left hover:bg-surface-2",
          compact ? "min-h-10 px-2" : "min-h-10 px-2 -mx-2",
        )}
      >
        <span className={cx("truncate font-semibold text-ink", compact ? "text-body" : "text-heading")}>{workspace.name}</span>
        <ChevronsUpDown className="size-4 shrink-0 text-muted" aria-hidden />
      </button>
      {open && (
        <div role="menu" aria-label="Your workspaces" className={cx(panelClass, "left-0 w-[min(22rem,calc(100vw-2rem))] p-1.5")}>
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
