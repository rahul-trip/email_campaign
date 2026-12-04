import { Link } from "@tanstack/react-router";
import { LogOut } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "../../lib/cx";
import { buttonClass } from "../../ui/core";
import { LogoMark } from "../../ui/Logo";
import { Ring } from "../../ui/viz";

/**
 * The full-screen frame: logo, progress ring with the step, and a way out (`finished`: nothing is left to finish later).
 * `solid`: an opaque header, so nothing that scrolls under it shows through (a job seeker's setup).
 * `hold`: why the way out waits (a save in flight); the link then says so and goes nowhere.
 */
export function Frame({
  children,
  progress,
  stepLabel,
  finished,
  steps,
  solid,
  hold,
}: {
  children?: ReactNode;
  progress?: number;
  stepLabel?: string;
  finished?: boolean;
  /** What stands in the middle instead of the ring. */ steps?: ReactNode;
  solid?: boolean;
  hold?: string;
}) {
  return (
    <div className="min-h-screen bg-bg">
      <header className={cx("sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-line px-4 sm:gap-4 sm:px-6", solid ? "bg-bg" : "glass")} data-testid="onboarding-header">
        <span className="flex shrink-0 items-center gap-2.5">
          <LogoMark size={36} />
          <span className="hidden text-heading font-bold text-ink sm:inline">Outbound</span>
        </span>
        {steps}
        {!steps && progress !== undefined && (
          <span className="mx-auto flex min-w-0 items-center gap-2 rounded-full border border-line bg-surface px-2.5 py-1 sm:gap-3 sm:px-3">
            <Ring share={progress} size={28} stroke={4} tone="good" title={`${Math.round(progress * 100)}% set up`} />
            <span className="truncate text-small font-semibold text-ink">{stepLabel}</span>
            <span className="tnum hidden text-small text-muted sm:inline">{Math.round(progress * 100)}% done</span>
          </span>
        )}
        {!finished && (
          <Link
            to="/"
            aria-label="Save and finish later"
            aria-disabled={hold ? true : undefined}
            title={hold}
            onClick={(event) => hold && event.preventDefault()}
            className={buttonClass("ghost", "sm", cx("ml-auto shrink-0 pointer-coarse:h-11", hold && "cursor-progress opacity-60"))}
          >
            <LogOut className="size-4" aria-hidden /> <span className="hidden sm:inline">Save and finish later</span>
            <span className="sm:hidden">Later</span>
          </Link>
        )}
      </header>
      {children}
    </div>
  );
}
