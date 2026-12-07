/** Settings → Webhook: the address and signing secret another system uses to add companies here. */
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { client, ok } from "../../api/client";
import { useSay } from "../../lib/words";
import { Block, Button, ErrorState } from "../../ui/core";
import { Notice } from "../../ui/Notice";
import { ConfirmDialog } from "../../ui/overlay";
import { StatusBadge } from "../../ui/badges";
import { AdminOnly, CopyBox, Details, Panel, Problem, useAdmin, useViewing } from "./parts";

const FIELDS: [string, string, string][] = [
  ["event_id", "Always", "Any text, unique per event. Sending the same one again changes nothing, so a retry is safe."],
  ["website / company / email", "At least one", "The company's website or domain, its name, or a person's work email (its domain can stand in for the website)."],
  ["person, title, linkedin", "Optional", "Someone to write to first, their job title and their LinkedIn address."],
  ["country", "Optional", "Name or code, for example UK or Germany."],
  ["notes, priority", "Optional", "Context the writer may use, and a number (higher goes first)."],
  ["targets", "Instead of the fields above", "A list of up to 200, each with the same fields. One event_id covers the whole list."],
];

const SINGLE = `{
  "event_id": "crm-2026-10-27-0001",
  "targets": [
    { "website": "northwind-energy.co.uk", "company": "Northwind Energy", "country": "UK", "notes": "Met at the grid forecasting meetup" },
    { "website": "sunvale.de", "company": "Sunvale GmbH", "country": "Germany" }
  ]
}`;

const ONE = `{
  "event_id": "crm-2026-10-27-0002",
  "website": "northwind-energy.co.uk",
  "company": "Northwind Energy"
}`;

const REPLY = `{
  "duplicate": false,
  "batch_id": "0193f0c2-…",
  "rows": [
    { "status": "accepted", "domain": "northwind-energy.co.uk", "reason": null },
    { "status": "merged", "domain": "sunvale.de", "reason": null }
  ]
}`;

export function WebhookTab() {
  const admin = useAdmin();
  const viewing = useViewing();
  const say = useSay();
  const info = useQuery({ queryKey: ["webhook"], queryFn: () => ok(client.GET("/api/integrations/webhook")), enabled: admin && !viewing });
  const [asking, setAsking] = useState(false);
  const [shown, setShown] = useState<string | null>(null);
  const rotate = useMutation({
    mutationFn: () => ok(client.POST("/api/integrations/webhook/rotate")),
    onSuccess: (made) => {
      setShown(made.secret);
      setAsking(false);
      void info.refetch();
    },
  });
  if (!admin || viewing) return <AdminOnly what="manage the webhook" />;
  if (info.isError) return <ErrorState onRetry={() => void info.refetch()} />;
  if (!info.data) return <Block className="h-56" />;
  const url = `${window.location.origin}${info.data.path}`;
  const on = info.data.configured;
  const curl = `BODY='${SINGLE.replace(/\s*\n\s*/g, " ")}'
TS=$(date +%s)
SIG=$(printf '%s.%s' "$TS" "$BODY" | openssl dgst -sha256 -hmac "$WEBHOOK_SECRET" | sed 's/^.* //')

curl -X POST '${url}' \\
  -H 'Content-Type: application/json' \\
  -H "X-Timestamp: $TS" \\
  -H "X-Signature: sha256=$SIG" \\
  --data "$BODY"`;
  return (
    <>
      <Panel
        title="Webhook"
        subtitle={say("Let a CRM, a form or a script add targets here. Requests are signed, so nothing else can.", "Let a form or a script add companies here. Requests are signed, so nothing else can.")}
        actions={<StatusBadge kind={on ? "pass" : "unknown"} label={on ? "On" : "Off"} />}
      >
        <div className="space-y-4">
          <div>
            <div className="mb-1 text-small font-semibold text-ink-2">Send a POST to</div>
            <CopyBox text={url} label="Webhook address" />
          </div>
          {shown && (
            <Notice tone="warn" title="Your signing secret. Copy it now: it is not shown again.">
              <div className="mt-2">
                <CopyBox text={shown} label="Signing secret" />
              </div>
            </Notice>
          )}
          <div className="flex flex-wrap items-center gap-3">
            <Button variant={on ? "secondary" : "primary"} busy={rotate.isPending} onClick={() => (on ? setAsking(true) : rotate.mutate())}>
              {on ? "Make a new secret" : "Turn the webhook on"}
            </Button>
            <span className="text-small text-muted">{on ? "A secret is set. It cannot be shown again; make a new one if it is lost." : "Off until you make a secret."}</span>
          </div>
          <Problem error={rotate.error} />
        </div>
      </Panel>
      <Details summary="Show how to sign and send a request">
        <p className="text-small text-ink-2">
          Send the body as JSON with two headers: <code className="font-mono">X-Timestamp</code> (the time in seconds) and <code className="font-mono">X-Signature</code>, which is <code className="font-mono">sha256=</code> followed by the HMAC-SHA256 of <code className="font-mono">timestamp.body</code> made with your secret. A request more than five minutes old is refused.
        </p>
        <table className="w-full text-small">
          <thead>
            <tr className="text-left text-muted">
              <th className="py-1 pr-3 font-semibold">Field</th>
              <th className="py-1 pr-3 font-semibold">When</th>
              <th className="py-1 font-semibold">What it is</th>
            </tr>
          </thead>
          <tbody>
            {FIELDS.map(([field, when, what]) => (
              <tr key={field} className="border-t border-line align-top">
                <td className="py-1.5 pr-3 font-mono text-ink">{field}</td>
                <td className="py-1.5 pr-3 text-muted">{when}</td>
                <td className="py-1.5 text-ink-2">{what}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="text-small font-semibold text-ink-2">One target</div>
        <CopyBox block label="One target" text={ONE} />
        <div className="text-small font-semibold text-ink-2">Several targets</div>
        <CopyBox block label="Example body" text={SINGLE} />
        <div className="text-small font-semibold text-ink-2">Sending it with curl, after setting WEBHOOK_SECRET</div>
        <CopyBox block label="Example curl command" text={curl} />
        <div className="text-small font-semibold text-ink-2">The reply (a repeated event_id answers {`{"duplicate": true}`})</div>
        <CopyBox block label="Example reply" text={REPLY} />
      </Details>
      <ConfirmDialog open={asking} danger title="Make a new secret?" confirmLabel="Make a new secret" busy={rotate.isPending} onCancel={() => setAsking(false)} onConfirm={() => rotate.mutate()}>
        The old secret stops working at once. Update every system that sends here with the new one.
        <Problem error={rotate.error} className="mt-3" />
      </ConfirmDialog>
    </>
  );
}
