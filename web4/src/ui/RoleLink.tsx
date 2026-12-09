import { ExternalLink } from "lucide-react";
import { cx } from "../lib/cx";

/** An address worth opening: http(s) only (never javascript: or data:), or null. */
export function safeHttp(url?: string | null): { href: string; host: string } | null {
  if (!url) return null;
  try {
    const u = new URL(url.trim());
    return u.protocol === "https:" || u.protocol === "http:" ? { href: u.href, host: u.hostname.replace(/^www\./, "") } : null;
  } catch {
    return null;
  }
}

/**
 * A role's title as the link itself (new tab), with the host it goes to as muted text. A role without
 * its own address links to the company's job board or careers page when research found one (said so
 * in a muted label); with neither the title stays plain beside "No link found". Never builds an address.
 */
export function RoleTitleLink({ title, url, fallbackUrl, fallbackLabel = "Listed on their job board", noLinkNote = true, className }: { title: string; url?: string | null; fallbackUrl?: string | null; fallbackLabel?: string; noLinkNote?: boolean; className?: string }) {
  const own = safeHttp(url);
  const link = own ?? safeHttp(fallbackUrl);
  if (!link) {
    return (
      <span className={cx("min-w-0 [overflow-wrap:anywhere]", className)}>
        {title}
        {noLinkNote && <span className="ml-1.5 text-small font-normal text-muted">No link found</span>}
      </span>
    );
  }
  return (
    <span className={cx("min-w-0 [overflow-wrap:anywhere]", className)}>
      <a href={link.href} target="_blank" rel="noopener noreferrer" className="rounded underline decoration-line-strong underline-offset-4 hover:text-primary hover:decoration-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">
        {title}
        <ExternalLink className="ml-1 inline size-3.5 align-baseline text-muted" aria-hidden />
        <span className="sr-only"> ({own ? "opens the posting" : `${fallbackLabel.toLowerCase()}, opens`} in a new tab)</span>
      </a>
      <span className="ml-1.5 text-small font-normal text-muted">{own ? link.host : `${fallbackLabel} · ${link.host}`}</span>
    </span>
  );
}
