/**
 * Staff → Activity: Insights (how people use the product) above Events (what they did, row by row).
 * Staff are left out unless asked. Insights: GET /api/admin/activity/insights; Events:
 * GET /api/admin/activity/page. The filters live in the address.
 */
import { Download } from "lucide-react";
import { Suspense, lazy, useState } from "react";
import { Block, Button, buttonClass, PageHeader } from "../../ui/core";
import { Dialog } from "../kit";
import EventsSection, { windowOf } from "./Events";
import { useUrl } from "./helpers";

const Insights = lazy(() => import("./Insights")); // charts: loaded only on this page

export function ActivityPage() {
  const [get] = useUrl();
  const [asking, setAsking] = useState(false);
  const range = windowOf(get("edays", "7") as "7", get("from"), get("to"));
  const csv = new URLSearchParams();
  for (const [key, param] of [["q", "q"], ["who", "user_id"], ["customer", "workspace_id"], ["wtype", "kind"], ["channel", "channel"]] as const) if (get(key)) csv.set(param, get(key));
  if (range.since) csv.set("since", range.since);
  if (range.until) csv.set("until", range.until);
  if (get("staff") === "1") csv.set("include_staff", "true");
  const audience = new URLSearchParams({ marketing_only: "true" });
  if (get("ikind")) audience.set("kind", get("ikind"));
  audience.set("since", new Date(Date.now() - Number(get("idays", "30")) * 86400000).toISOString());
  return (
    <>
      <PageHeader
        title="Activity"
        subtitle="What people do in the product: who, which customer, and when. Staff are left out."
        actions={
          <>
            <Button variant="secondary" size="sm" onClick={() => setAsking(true)}><Download className="size-4" aria-hidden /> Marketing audience CSV</Button>
            <a href={`/api/admin/activity.csv?${csv}`} className={buttonClass("secondary", "sm")}><Download className="size-4" aria-hidden /> Export CSV</a>
          </>
        }
      />
      {asking && (
        <Dialog
          title="Export the audience list?"
          onClose={() => setAsking(false)}
          footer={
            <>
              <Button variant="secondary" onClick={() => setAsking(false)}>Cancel</Button>
              <a href={`/api/admin/activity/audience.csv?${audience}`} onClick={() => setAsking(false)} className={buttonClass("primary", "md")}>Download the CSV</a>
            </>
          }
        >
          <p className="text-body text-ink-2">The file holds the email addresses of people who agreed to hear from us, for the Insights period and kind. It is personal data: keep it only as long as you need it and share it only for the mailing it is for.</p>
        </Dialog>
      )}
      <Suspense fallback={<Block className="mb-8 h-64 w-full" />}>
        <Insights />
      </Suspense>
      <EventsSection />
    </>
  );
}
