/** Policies & privacy: the country rules table, the release strip and the workspace's own switch (screen 94). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Ban, Check, FileText, Plus, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { client, ok } from "../../api/client";
import { cx } from "../../lib/cx";
import { useMode } from "../../mode/ModeContext";
import { Block, Button, Card, Empty, ErrorState } from "../../ui/core";
import { ConfirmDialog, useToast } from "../../ui/overlay";
import { Panel, Problem, SettingRow } from "../settings/parts";
import { PolicyDialog } from "./PolicyDialog";
import { RULE_LABEL, ruleCountry, type Policy, type Rule } from "./policy";

const RULE_LOOK: Record<Rule, { icon: typeof Check; tone: string }> = {
  allow: { icon: Check, tone: "bg-good-soft text-good" },
  allow_with_footer: { icon: FileText, tone: "bg-working-soft text-working" },
  consent_required: { icon: ShieldAlert, tone: "bg-attention-soft text-attention" },
  block: { icon: Ban, tone: "bg-error-soft text-error" },
};

function RulePill({ rule }: { rule: Rule }) {
  const { icon: Icon, tone } = RULE_LOOK[rule];
  return (
    <span className={cx("inline-flex min-h-6 items-center gap-1 rounded-full px-2.5 text-label font-semibold whitespace-nowrap", tone)}>
      <Icon className="size-3.5" aria-hidden />
      {RULE_LABEL[rule]}
    </span>
  );
}

/** `can`: a workspace admin (COMPLIANCE_WRITE). Members and staff looking in only read. */
export function PoliciesBody({ can }: { can: boolean }) {
  const policies = useQuery({ queryKey: ["policies"], queryFn: () => ok(client.GET("/api/settings/policies")) });
  const [editing, setEditing] = useState<Policy | "new" | null>(null);
  const rows = [...(policies.data ?? [])].sort((x, y) => ruleCountry(x.country_code).localeCompare(ruleCountry(y.country_code)));
  return (
    <>
      <Card as="section" className="overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
          <h2 className="text-title font-semibold text-ink">Country rules</h2>
          {can && (
            <Button variant="secondary" onClick={() => setEditing("new")}>
              <Plus className="size-4" aria-hidden /> Add a country
            </Button>
          )}
        </div>
        {policies.isError ? (
          <div className="p-5">
            <ErrorState onRetry={() => void policies.refetch()} />
          </div>
        ) : !policies.data ? (
          <div className="p-5">
            <Block className="h-40" />
          </div>
        ) : rows.length === 0 ? (
          <div className="p-5">
            <Empty title="No country rules yet">Countries without a rule are held until one is added.</Empty>
          </div>
        ) : (
          <>
            <p className="border-b border-line px-5 py-3 text-small text-muted">
              {rows.filter((p) => !p.reviewed_by).length === 0 ? "Every rule has been reviewed by a lawyer." : `${rows.filter((p) => !p.reviewed_by).length} of ${rows.length} rules are not reviewed by a lawyer yet.`}
            </p>
            <ul className="divide-y divide-line sm:hidden">
              {rows.map((p) => (
                <li key={p.country_code} className="flex flex-wrap items-center gap-2 px-4 py-3">
                  <span className="min-w-0 flex-1 text-ink">{ruleCountry(p.country_code)}</span>
                  <RulePill rule={p.rule} />
                  {!p.reviewed_by && <span className="text-small font-semibold text-attention">Not reviewed</span>}
                  {can && <Button variant="tertiary" size="sm" onClick={() => setEditing(p)} aria-label={`Edit ${ruleCountry(p.country_code)}`}>Edit</Button>}
                </li>
              ))}
            </ul>
          <div className="relative hidden overflow-x-auto sm:block">
            <table className="w-full text-body">
              <thead className="bg-surface-2 text-left text-small text-muted">
                <tr>
                  <th className="px-4 py-2 font-semibold">Country</th>
                  <th className="px-4 py-2 font-semibold">Rule</th>
                  <th className="px-4 py-2 font-semibold">Footer</th>
                  <th className="px-4 py-2 font-semibold">Reviewed by</th>
                  <th className="px-4 py-2 font-semibold">Version</th>
                  {can && (
                    <th className="px-4 py-2">
                      <span className="sr-only">Edit</span>
                    </th>
                  )}
                </tr>
              </thead>
              <tbody>
                {rows.map((p) => (
                  <tr key={p.country_code} className="border-t border-line">
                    <td className="px-4 py-3 whitespace-nowrap text-ink">{ruleCountry(p.country_code)}</td>
                    <td className="px-4 py-3">
                      <RulePill rule={p.rule} />
                    </td>
                    <td className="px-4 py-3 text-small text-muted" title={p.footer_template ?? undefined}>
                      <span className="block max-w-56 truncate 2xl:max-w-80">{p.footer_template ? "Legal name + postal address" : "–"}</span>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      {p.reviewed_by ? (
                        <span className="text-small text-ink-2">{p.reviewed_by}</span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-small font-semibold text-attention">
                          <AlertTriangle className="size-4" aria-hidden /> Not reviewed
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-ink-2 tabular-nums">{p.version}</td>
                    {can && (
                      <td className="px-4 py-3 text-right">
                        <Button variant="tertiary" size="sm" onClick={() => setEditing(p)} aria-label={`Edit ${ruleCountry(p.country_code)}`}>
                          Edit
                        </Button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          </>
        )}
      </Card>
      <ReleaseStrip can={can} />
      <RulesSwitch can={can} />
      {can && <PolicyDialog open={editing !== null} policy={editing === "new" ? null : editing} taken={rows.map((p) => p.country_code)} onClose={() => setEditing(null)} />}
    </>
  );
}

/** The country holds the server knows (services/leads.py::_POLICY_HOLDS), counted one query each. */
const COUNTRY_HOLDS = ["country_unknown", "consent_required", "entity_unknown"] as const;

/**
 * The release strip. The server gives no count of the accounts a changed rule no longer holds (it
 * works that out only when releasing), so the number shown is every account a country rule holds.
 */
function ReleaseStrip({ can }: { can: boolean }) {
  const { words } = useMode();
  const toast = useToast();
  const queryClient = useQueryClient();
  const held = useQuery({
    queryKey: ["companies", "country-holds"],
    queryFn: async () => {
      const pages = await Promise.all(COUNTRY_HOLDS.map((hold_reason) => ok(client.GET("/api/companies", { params: { query: { status: "held", hold_reason, limit: 1 } } }))));
      return pages.reduce((sum, page) => sum + page.total, 0);
    },
  });
  const release = useMutation({
    mutationFn: () => ok(client.POST("/api/companies/release-policy-holds")),
    onSuccess: (r) => {
      for (const key of ["companies", "status", "lead"]) void queryClient.invalidateQueries({ queryKey: [key] });
      toast({ message: r.released === 0 ? `None went on: each still needs its rule's fix.` : `${r.released} ${r.released === 1 ? words.record.toLowerCase() : words.records.toLowerCase()} went on.` });
    },
  });
  const n = held.data ?? 0;
  if (n === 0) return null;
  const records = n === 1 ? words.record.toLowerCase() : words.records.toLowerCase();
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface px-4 py-3">
      <p className="min-w-0 text-body text-ink-2">
        {n} {records} {n === 1 ? "is" : "are"} held by a country rule. Any a rule no longer holds can go on.
      </p>
      {can && (
        <Button variant="secondary" busy={release.isPending} onClick={() => release.mutate()}>
          Release {words.records.toLowerCase()} the rules no longer hold
        </Button>
      )}
      <Problem error={release.error} className="basis-full" />
    </div>
  );
}

/** The workspace's own switch, under the table. Staff switched the rules on; the workspace may still switch them off. */
function RulesSwitch({ can }: { can: boolean }) {
  const { words } = useMode();
  const record = words.record.toLowerCase();
  const queryClient = useQueryClient();
  const [confirming, setConfirming] = useState(false);
  const flip = useMutation({
    mutationFn: () => ok(client.PUT("/api/settings/workspace", { body: { country_policy_enabled: false } })),
    onSuccess: () => {
      setConfirming(false);
      void queryClient.invalidateQueries({ queryKey: ["workspace-settings"] });
    },
  });
  return (
    <Panel title="Country rules are on" subtitle={`Each ${record} is checked against its country's rule at every step. Working defaults, not legal advice.`}>
      <SettingRow title="Check every country's rule" hint={`Off, no ${record} is held or blocked because of its country; you are responsible for that.`}>
        {can ? (
          <Button variant="danger" onClick={() => setConfirming(true)}>
            Switch off
          </Button>
        ) : (
          <span className="text-small text-muted">Only admins change this.</span>
        )}
      </SettingRow>
      <ConfirmDialog open={confirming} danger title="Switch country rules off for the whole workspace?" confirmLabel="Switch off" busy={flip.isPending} onCancel={() => setConfirming(false)} onConfirm={() => flip.mutate()}>
        <p>
          {words.records} in countries that need consent or forbid cold email will go ahead. You are responsible for that. Do not contact still applies, and switching back on later holds {words.records.toLowerCase()} again rather than ending them.
        </p>
        <Problem error={flip.error} className="mt-3" />
      </ConfirmDialog>
    </Panel>
  );
}
