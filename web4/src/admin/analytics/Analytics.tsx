/**
 * Staff Analytics (/admin/analytics): vendor, source and model performance across customers, in five
 * tabs. Platform staff only (ADR 0057). Loaded lazily, so recharts stays out of every other page.
 */
import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useCallback, useState } from "react";
import { client, ok } from "../../api/client";
import { ago } from "../../lib/format";
import { Button, PageHeader } from "../../ui/core";
import { Segmented, Select } from "../../ui/form";
import { useParam } from "../nav";
import { ZoomProvider } from "./charts";
import { CostsTab, ModelsTab, SourcesTab, VendorsTab, WaterfallTab } from "./tabs";
import { PERIODS, Tabs, downloadCsv, type CsvTable } from "./ui";

const TABS = [
  { id: "vendors", label: "Vendors" },
  { id: "email", label: "Email finding" },
  { id: "sources", label: "Discovery sources" },
  { id: "models", label: "AI models" },
  { id: "costs", label: "Costs" },
] as const;
const PANEL = "analytics-panel";

export default function AnalyticsPage() {
  const [tab, setTab] = useParam("tab", "vendors");
  const [days, setDays] = useParam("days", "30");
  const [workspace, setWorkspace] = useParam("workspace");
  const [kind, setKind] = useParam("kind");
  const [csv, setCsv] = useState<CsvTable | null>(null);
  const [loaded, setLoaded] = useState(0);
  const onLoaded = useCallback((when: number) => setLoaded(when), []);
  const customers = useQuery({
    queryKey: ["admin", "customers", "names"],
    queryFn: () => ok(client.GET("/api/admin/customers", { params: { query: {} } })),
    staleTime: 60_000,
  });
  const filters = { days: Number(days) || 30, workspace, kind };
  const current = TABS.some((t) => t.id === tab) ? tab : "vendors";
  const props = { ...filters, setCsv, onLoaded };
  // A new period, workspace or kind starts unzoomed: the zoom provider remounts with the filters.
  const reset = `${tab}|${days}|${workspace}|${kind}`;
  return (
    <>
      <PageHeader
        title="Analytics"
        subtitle="Vendor, source and model performance across all customers. Staff only."
        actions={
          <Button variant="primary" disabled={!csv} onClick={() => csv && downloadCsv(csv)}>
            <Download className="size-4" aria-hidden /> Export CSV
          </Button>
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Segmented label="Period" value={PERIODS.some((p) => p.value === days) ? days : "30"} onChange={setDays} options={PERIODS} />
        <div className="w-52">
          <Select aria-label="Workspace" value={workspace} onChange={(e) => setWorkspace(e.target.value)}>
            <option value="">All workspaces</option>
            {(customers.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </Select>
        </div>
        <div className="w-44">
          <Select aria-label="Kind" value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="">All kinds</option>
            <option value="seller">Customer search</option>
            <option value="job_seeker">Job search</option>
          </Select>
        </div>
        {loaded > 0 && <span className="text-small text-muted">Updated {ago(new Date(loaded).toISOString())}</span>}
      </div>
      <Tabs tabs={TABS} value={current} onChange={setTab} label="Analytics" panelId={PANEL} />
      <div id={PANEL} role="tabpanel" aria-labelledby={`${PANEL}-tab-${current}`} tabIndex={-1} className="pt-4">
        <ZoomProvider key={reset}>
          {current === "vendors" && <VendorsTab {...props} />}
          {current === "email" && <WaterfallTab {...props} />}
          {current === "sources" && <SourcesTab {...props} />}
          {current === "models" && <ModelsTab {...props} />}
          {current === "costs" && <CostsTab {...props} />}
        </ZoomProvider>
      </div>
    </>
  );
}
