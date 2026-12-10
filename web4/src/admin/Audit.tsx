import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { client, ok, type Schemas } from "../api/client";
import { buttonClass, Empty, PageHeader } from "../ui/core";
import { Button } from "../ui/core";
import { Field, Input } from "../ui/form";
import { FilterPill } from "../ui/nav";
import { Gate, Pill, SearchField, SortTh, Table, Td, Th, When, useSort } from "./kit";
import { useState } from "react";
import { useParam } from "./nav";

type Row = Schemas["AuditOut"];

/** What an entry is about, in words a person filters by, instead of ~80 raw action codes. */
const CATEGORIES = [
  { id: "signins", label: "Sign-ins", test: /^(sessions_|password_|api_token_|mcp_|user_|account_deleted|platform_role|platform_invit|invitation_revoked|join_code_failed)/ },
  { id: "customers", label: "Customers", test: /^(customer_|workspace_|status_changed|engine_|country_rules|review_limit|deletion_|superadmin_viewed|member_|role_changed|join_)/ },
  { id: "credits", label: "Credits & plans", test: /^(credits_|grant_|override_|work_resumed|plan_|access_extended|default_plan|credit_value|llm_charges)/ },
  { id: "vendors", label: "Vendors & keys", test: /^(vendor_|llm_settings|model_|models_chosen)/ },
  { id: "mailboxes", label: "Mailboxes", test: /^mailbox_/ },
  { id: "pages", label: "Pages", test: /^proof_page_/ },
] as const;
const categoryOf = (action: string) => CATEGORIES.find((c) => c.test.test(action))?.id ?? "other";
const LABEL: Record<string, string> = { ...Object.fromEntries(CATEGORIES.map((c) => [c.id, c.label])), other: "Other" };

export function AuditPage() {
  const [category, setCategory] = useParam("category");
  const [q] = useParam("q");
  const [limit, setLimit] = useState(300);
  const sorter = useSort<Row>({ when: (a) => new Date(a.at).getTime(), who: (a) => a.actor, customer: (a) => a.workspace, what: (a) => a.action });
  const [since, setSince] = useParam("since");
  const [until, setUntil] = useParam("until");
  const query = { since: since ? new Date(`${since}T00:00:00`).toISOString() : undefined, limit };
  const rows = useQuery({ queryKey: ["admin", "audit", query], queryFn: () => ok(client.GET("/api/admin/audit", { params: { query } })) });
  const csv = since ? `?since=${encodeURIComponent(query.since ?? "")}` : "";
  const end = until ? new Date(`${until}T23:59:59`).getTime() : null;
  const needle = q.trim().toLowerCase();
  const matches = (a: Row) =>
    (!end || new Date(a.at).getTime() <= end) && (!needle || [a.actor, a.workspace, a.note ?? "", a.action.replaceAll("_", " ")].some((t) => t.toLowerCase().includes(needle)));
  const filtered = Boolean(category || q || since || until);
  const [, setQ] = useParam("q");
  const clear = () => [setCategory, setQ, setSince, setUntil].forEach((set) => set(""));
  return (
    <>
      <PageHeader
        title="Audit log"
        subtitle="Every change an admin makes, and every time a superadmin opens a workspace."
        actions={
          <a href={`/api/admin/audit.csv${csv}`} className={buttonClass("secondary", "sm")}>
            <Download className="size-4" aria-hidden /> Export CSV
          </a>
        }
      />
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <SearchField label="Search" className="w-64" placeholder="Person, customer or note" />
        <Field label="From">{(p) => <Input {...p} type="date" value={since} onChange={(e) => setSince(e.target.value)} />}</Field>
        <Field label="To">{(p) => <Input {...p} type="date" value={until} onChange={(e) => setUntil(e.target.value)} />}</Field>
      </div>
      <Gate query={rows} rows={6}>
        {(all) => {
          const inRange = all.filter(matches);
          const counts = new Map<string, number>();
          for (const a of inRange) counts.set(categoryOf(a.action), (counts.get(categoryOf(a.action)) ?? 0) + 1);
          const shown = sorter.apply(category ? inRange.filter((a) => categoryOf(a.action) === category) : inRange);
          return (
            <>
              <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Category">
                {[...CATEGORIES.map((c) => c.id as string), "other"].map((id) => (
                  <FilterPill key={id} label={LABEL[id]!} count={counts.get(id) ?? 0} selected={category === id} onToggle={() => setCategory(category === id ? "" : id)} />
                ))}
              </div>
              {shown.length === 0 ? (
                <Empty title="Nothing recorded for that" action={filtered ? <Button variant="secondary" onClick={clear}>Clear the filters</Button> : undefined}>
                  {filtered ? "Change or clear the filters." : "Admin changes will show here."}
                </Empty>
              ) : (
                <>
                  <Table>
                    <thead>
                      <tr>
                        <SortTh id="when" label="When" s={sorter} />
                        <SortTh id="who" label="Who" s={sorter} />
                        <SortTh id="customer" label="Customer" s={sorter} />
                        <SortTh id="what" label="What happened" s={sorter} />
                        <Th>Note</Th>
                      </tr>
                    </thead>
                    <tbody>
                      {shown.map((a) => (
                        <tr key={a.id} className="align-top">
                          <Td label="When" className="whitespace-nowrap"><When iso={a.at} time /></Td>
                          <Td label="Who" className="text-small">{a.actor || "Not known"}</Td>
                          <Td label="Customer">{a.workspace || <span className="text-muted">None</span>}</Td>
                          <Td label="What happened">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-medium">{a.action.replaceAll("_", " ")}</span>
                              <Pill tone="muted">{LABEL[categoryOf(a.action)]}</Pill>
                            </div>
                            {Object.keys(a.data).length > 0 && (
                              <details className="mt-1">
                                <summary className="min-h-6 cursor-pointer text-small text-muted">Details</summary>
                                <pre className="mt-1 max-w-md overflow-x-auto rounded-lg bg-surface-2 p-2 font-mono text-label whitespace-pre-wrap text-ink-2">{JSON.stringify(a.data, null, 2)}</pre>
                              </details>
                            )}
                          </Td>
                          <Td label="Note" className="text-muted">{a.note}</Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                  {all.length >= limit && (
                    <div className="mt-3 flex flex-wrap items-center gap-3">
                      <p className="text-small text-muted">Showing the latest {all.length} entries. Set a From date or export the CSV for more.</p>
                      <Button variant="secondary" onClick={() => setLimit(limit + 300)}>Show 300 more</Button>
                    </div>
                  )}
                </>
              )}
            </>
          );
        }}
      </Gate>
    </>
  );
}
