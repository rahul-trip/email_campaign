import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { useIsAdmin } from "../../app/session";
import { moment } from "../../lib/format";
import { useMode } from "../../mode/ModeContext";
import { Button, Card } from "../../ui/core";
import { Notice } from "../../ui/Notice";
import { SkipRule } from "../needsyou/SkipRule";
import { useAct } from "./act";
import type { Company, Row } from "./data";

const STAGE: Record<string, string> = { gate: "Fit check", contacts: "Contacts", email: "Email", copy: "Writing", deliver: "Saving to the mailbox" };
/** Nothing is left to check once the message has left or the record is closed. */
const FINISHED = new Set(["in_sequence", "replied", "completed", "rejected", "suppressed"]);

/**
 * The country rule on one record: a skip is shown to everyone who can read it (from which step,
 * when, why); skipping and putting the rule back need `compliance.write`, which admins hold.
 */
export function CountryRuleCard({ company, events, locked }: { company: Company; events: Schemas["TimelineOut"][]; locked: boolean }) {
  const { mode, words } = useMode();
  const admin = useIsAdmin();
  const act = useAct();
  const [skipping, setSkipping] = useState(false);
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")) });
  const from = company.policy_skip_from;
  const canChange = admin && !locked && !FINISHED.has(company.status);
  const offer = !from && canChange && settings.data?.country_rules === "on";
  if (!from && !offer) return null;
  const granted = [...events].reverse().find((e) => e.entity_type === "company" && e.entity_id === company.id && e.type === "policy_skip_granted");
  const why = typeof granted?.data.reason === "string" ? granted.data.reason : "";
  const step = from ? (from === "email" && mode === "job" ? "Address" : (STAGE[from] ?? from)) : "";
  const record = words.record.toLowerCase();
  return (
    <Card as="section" aria-labelledby="country-rule" className="p-5">
      <h2 id="country-rule" className="mb-3 text-title font-semibold text-ink">
        Country rule
      </h2>
      {from ? (
        <>
          <Notice tone="warn" title={`Skipped from "${step}" on`}>
            {granted && <p>{moment(granted.at)}</p>}
            {why && <p className="break-words">Why: {why}</p>}
            <p>Do not contact still applies.</p>
          </Notice>
          {/* The server refuses to put the rule back once the message is approved. */}
          {canChange && company.status !== "approved" && (
            <Button
              size="sm"
              variant="secondary"
              className="mt-3"
              busy={act.is("restore-rule")}
              onClick={() => void act.run("restore-rule", () => ok(client.DELETE("/api/companies/{company_id}/policy-skip", { params: { path: { company_id: company.id } } })), { done: "The country rule applies again." })}
            >
              Apply the rule again
            </Button>
          )}
        </>
      ) : skipping ? (
        <SkipRule company={company as unknown as Row} onClose={() => setSkipping(false)} />
      ) : (
        <Button size="sm" variant="secondary" onClick={() => setSkipping(true)}>
          Skip the country rule for this {record}
        </Button>
      )}
    </Card>
  );
}
