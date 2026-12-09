import { Link, useRouterState } from "@tanstack/react-router";
import { MapPinX } from "lucide-react";
import { useMode } from "../mode/ModeContext";
import { buttonClass } from "../ui/core";

/**
 * An address inside a workspace that leads nowhere (screen 97). The shell stays usable; the page
 * says what may have happened, shows the address, and offers the two ways on.
 */
export function NotFound() {
  const { words } = useMode();
  const records = words.records;
  const path = useRouterState({ select: (s) => s.location.href });
  const shortPath = path.length > 48 ? `${path.slice(0, 47)}…` : path;
  return (
    <div className="mx-auto flex min-h-[60vh] max-w-xl flex-col items-center justify-center gap-3 px-4 text-center">
      <span className="flex size-14 items-center justify-center rounded-full bg-surface-3 text-ink-2">
        <MapPinX className="size-6" aria-hidden />
      </span>
      <h1 className="text-page font-semibold text-ink">We can't find that page</h1>
      <p className="text-body text-ink-2">
        The link may be old, or the {words.record.toLowerCase()} may have been deleted. Nothing in your workspace changed.
      </p>
      <p className="max-w-full font-mono text-small break-all text-muted" title={path}>
        {shortPath}
      </p>
      <div className="mt-2 flex flex-wrap justify-center gap-3">
        <Link to="/" className={buttonClass("primary")}>
          Go to {words.home}
        </Link>
        <Link to="/leads" className={buttonClass("secondary")}>
          Open {records}
        </Link>
      </div>
      <p className="text-small text-muted">
        Press <kbd className="font-semibold">⌘K</kbd> to search for {words.record === "Company" ? "a company" : "an account"} or page.
      </p>
    </div>
  );
}
