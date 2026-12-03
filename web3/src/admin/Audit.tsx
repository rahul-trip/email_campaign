import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";
import { client, ok } from "../api/client";
import { Empty, Field, Input, PageHeader, QueryState, Select, Table, Td, Th } from "../ui/compat";
import { When } from "./bits";

/** What the log records about customers, people and the platform, for the filter. */
const ACTIONS = [
  // customers
  "customer_created", "workspace_created", "workspace_requested", "workspace_request_approved", "workspace_request_dismissed",
  "plan_changed", "access_extended", "status_changed", "engine_stopped", "engine_started", "country_rules_switched", "review_limit_changed",
  "mailbox_reconnect_forced", "proof_page_taken_down", "deletion_scheduled", "deletion_cancelled", "customer_deleted", "superadmin_viewed_workspace",
  // AI credits
  "credits_requested", "credits_granted", "credits_dismissed", "grant_revoked", "override_set", "override_revoked", "work_resumed",
  // people
  "platform_invited", "platform_invitation_accepted", "invitation_revoked", "member_invited", "member_joined", "member_removed", "role_changed",
  "join_requested", "join_approved", "join_rejected", "join_code_changed", "join_code_failed",
  "user_added", "user_disabled", "user_enabled", "user_deleted", "account_deleted", "platform_role_set",
  "sessions_revoked", "sessions_revoked_by_admin", "password_changed", "password_reset",
  "api_token_created", "api_token_revoked", "mcp_app_authorized", "mcp_app_disconnected",
  // the platform
  "platform_settings_changed", "plan_saved", "default_plan_set", "credit_value_set", "notice_sent",
  "vendor_key_replaced", "vendor_keys_added", "vendor_key_removed", "vendor_key_rolled_back", "vendor_key_revealed", "vendor_key_tested", "vendor_keys_imported",
  "vendor_paused", "vendor_resumed", "vendor_cap_set", "vendor_paused_by_cap",
  "llm_settings_changed", "llm_charges_changed", "model_saved", "model_removed", "model_tested", "models_chosen",
  // the lead directory
  "directory_entry_added", "directory_entry_changed", "directory_entry_removed", "directory_company_saved", "directory_company_removed",
  "directory_report_accepted", "directory_report_rejected", "directory_removal_confirmed",
];

export function AuditPage() {
  const [action, setAction] = useState("");
  const [since, setSince] = useState("");
  const query = { action: action || undefined, since: since ? new Date(since).toISOString() : undefined, limit: 300 };
  const rows = useQuery({ queryKey: ["admin", "audit", query], queryFn: () => ok(client.GET("/api/admin/audit", { params: { query } })) });
  const csv = new URLSearchParams(Object.entries({ action, since: since ? new Date(since).toISOString() : "" }).filter(([, v]) => v)).toString();
  return (
    <>
      <PageHeader
        title="Audit log"
        subtitle="Every change an admin makes, and every time a superadmin opens a workspace."
        actions={
          <a href={`/api/admin/audit.csv${csv ? `?${csv}` : ""}`} className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-line-strong px-3 text-body font-semibold hover:bg-surface-2">
            <Download className="size-3.5" aria-hidden /> Export CSV
          </a>
        }
      />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Field label="Action">
          <Select value={action} onChange={(e) => setAction(e.target.value)}>
            <option value="">All</option>
            {ACTIONS.map((a) => (
              <option key={a} value={a}>
                {a.replaceAll("_", " ")}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Since">
          <Input type="date" value={since} onChange={(e) => setSince(e.target.value)} />
        </Field>
      </div>
      <QueryState query={rows} rows={6} shape="table">
        {(all) =>
          all.length === 0 ? (
            <Empty title="Nothing recorded for that" />
          ) : (
            <div className="overflow-x-auto rounded-xl border border-line bg-surface">
              <Table>
                <thead>
                  <tr>
                    <Th>When</Th>
                    <Th>Who</Th>
                    <Th>Customer</Th>
                    <Th>Action</Th>
                    <Th>Note</Th>
                    <Th>Details</Th>
                  </tr>
                </thead>
                <tbody>
                  {all.map((a) => (
                    <tr key={a.id}>
                      <Td className="whitespace-nowrap"><When iso={a.at} time /></Td>
                      <Td className="text-small">{a.actor || "—"}</Td>
                      <Td>{a.workspace || "—"}</Td>
                      <Td className="font-medium">{a.action.replaceAll("_", " ")}</Td>
                      <Td className="text-muted">{a.note}</Td>
                      <Td className="max-w-xs truncate font-mono text-label text-muted">
                        <span title={JSON.stringify(a.data)}>{Object.keys(a.data).length ? JSON.stringify(a.data) : ""}</span>
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            </div>
          )
        }
      </QueryState>
    </>
  );
}
