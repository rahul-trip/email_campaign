import { useEffect, type RefObject } from "react";
import { DICTIONARY, modeOf, type Mode } from "../mode/dictionary";
import type { Schemas } from "../api/client";
import { cx } from "../lib/cx";

/** The shell's menus: only one is open at a time, so they share one state in the frame. */
export type MenuName = "switcher" | "phone-switcher" | "account" | "bell" | "feedback";
export type MenuProps = { open: boolean; onOpen: (open: boolean) => void };

/** Close a menu on a click outside it or on Escape, and give focus back to its button. */
export function useDismiss(root: RefObject<HTMLElement | null>, open: boolean, close: () => void) {
  useEffect(() => {
    if (!open) return;
    const away = (event: MouseEvent) => {
      if (!root.current?.contains(event.target as Node)) close();
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      close();
      root.current?.querySelector<HTMLElement>("[aria-expanded]")?.focus();
    };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", escape);
    };
  }, [root, open, close]);
}

/**
 * A workspace's mode badge, with the dot. Customer Search is filled with the primary colour; Job Search is a
 * surface with a teal border and dot. Takes the mode so the switcher can show other workspaces' badges too.
 */
export function ModeTag({ mode, className }: { mode: Mode; className?: string }) {
  const job = mode === "job";
  return (
    <span
      className={cx(
        "inline-flex min-h-6 shrink-0 items-center gap-1.5 rounded-full px-2.5 text-label font-semibold whitespace-nowrap",
        job ? "border border-(--teal) bg-surface text-ink" : "bg-primary text-primary-ink",
        className,
      )}
    >
      <span aria-hidden className={cx("size-1.5 rounded-full", job ? "bg-(--teal)" : "bg-primary-ink")} />
      {DICTIONARY[mode].name}
    </span>
  );
}

export const modeOfWorkspace = (w: { kind?: Schemas["WorkspaceKind"] | null }) => modeOf(w.kind);

/** Two initials for a person's avatar. */
export const initials = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("") || "?";

/** The panel every shell menu opens in: a surface card under its button. */
export const panelClass = "absolute z-50 mt-2 rounded-xl border border-line bg-surface shadow-3 animate-rise";
