import { useState } from "react";
import { cx } from "../lib/cx";

/**
 * A company's website icon, from DuckDuckGo's icon service (no cookies, no referrer; the server's
 * content policy allows that one host for images). The company's initial stands in while there is
 * no domain, or when the service has no icon. Decorative: the name beside it says who it is.
 */
export function LeadIcon({ domain, name, size = "md", className }: { domain?: string | null; name?: string | null; size?: "md" | "lg"; className?: string }) {
  const plain = (domain ?? "").trim().toLowerCase().replace(/^https?:\/\//, "").replace(/^www\./, "").split("/")[0];
  const [failed, setFailed] = useState<string | null>(null);
  const px = size === "lg" ? 28 : 20;
  const initial = (name || plain || "?").trim().charAt(0).toUpperCase();
  return (
    <span aria-hidden className={cx("inline-flex shrink-0 items-center justify-center overflow-hidden rounded-lg border border-line bg-surface-2 text-small font-semibold text-ink-2", size === "lg" ? "size-10" : "size-8", className)}>
      {plain && failed !== plain ? <img src={`https://icons.duckduckgo.com/ip3/${encodeURIComponent(plain)}.ico`} alt="" width={px} height={px} loading="lazy" referrerPolicy="no-referrer" onError={() => setFailed(plain)} /> : initial}
    </span>
  );
}
