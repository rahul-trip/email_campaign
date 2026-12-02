/** Outbound's own country rules: the ones every customer gets, and whether they are mandatory. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { client, isConflict, ok, type Schemas } from "../api/client";
import { cx } from "../lib/cx";
import { RULE_TONE, describe, type Policy } from "../lib/countryRules";
import { Button, Callout, Card, Confirm, Dialog, Empty, PageHeader, Problem, QueryState, Table, Td, Th } from "../ui/compat";
import { PlatformImpact, RuleFields, draftOf, ruleBody, useStable } from "./CountryRuleParts";

type Rules = Schemas["BaselineRulesOut"];

export function CountryRulesPage() {
  const rules = useQuery({ queryKey: ["admin", "country-rules"], queryFn: () => ok(client.GET("/api/admin/country-rules")) });
  return (
    <>
      <PageHeader title="Country rules" subtitle="The rules every customer gets. A customer may be stricter than these, never looser." />
      <QueryState query={rules} rows={5}>
        {(r) => (
          <div className="space-y-4">
            <Mandatory r={r} />
            <Baseline r={r} />
            <SavedEffect />
          </div>
        )}
      </QueryState>
    </>
  );
}

function Mandatory({ r }: { r: Rules }) {
  const queryClient = useQueryClient();
  // The state the person is being asked about: a refetch must not turn "make mandatory" into its opposite.
  const [asked, setAsked] = useState<{ forced: boolean; version: number } | null>(null);
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["admin"] });
  const save = useMutation({
    mutationFn: (body: { forced: boolean; version: number }) => ok(client.PUT("/api/admin/country-rules/forced", { body })),
    onSuccess: () => {
      setAsked(null);
      refresh();
    },
  });
  const close = () => {
    setAsked(null);
    save.reset();
  };
  return (
    <Card
      title={r.forced ? "Country rules are mandatory for every customer" : "Country rules are not mandatory for every customer"}
      subtitle={
        r.forced
          ? "No customer can switch country rules off or skip them for a lead, and the footer is always added."
          : "A customer may switch country rules off or skip them for a lead, unless they are mandatory for that customer."
      }
    >
      <Button variant={r.forced ? "danger-ghost" : "primary"} onClick={() => setAsked({ forced: !r.forced, version: r.version })}>
        {r.forced ? "Stop making them mandatory…" : "Make them mandatory for every customer…"}
      </Button>
      {asked && (
        <Confirm
          title={asked.forced ? "Make country rules mandatory for every customer?" : "Stop making country rules mandatory?"}
          confirmLabel={asked.forced ? "Make them mandatory" : "Stop making them mandatory"}
          busy={save.isPending}
          error={save.error}
          onClose={close}
          onConfirm={() => save.mutate(asked)}
        >
          {asked.forced ? (
            <>
              <p className="mb-2">Customers who switched the rules off, and leads that skip them, are checked again. What that does now:</p>
              <PlatformImpact forced />
            </>
          ) : (
            <p>Customers may switch country rules off again, and skips on single leads count again. Customers they are mandatory for on their own page are not changed.</p>
          )}
          {isConflict(save.error) && (
            <Button
              size="sm"
              variant="secondary"
              className="mt-2"
              onClick={() => {
                close();
                refresh();
              }}
            >
              Reload
            </Button>
          )}
        </Confirm>
      )}
    </Card>
  );
}

function Baseline({ r }: { r: Rules }) {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<Policy | "new" | null>(null);
  const [removing, setRemoving] = useState<Policy | null>(null);
  const remove = useMutation({
    mutationFn: (code: string) => ok(client.DELETE("/api/admin/country-rules/{country_code}", { params: { path: { country_code: code } } })),
    onSuccess: () => {
      setRemoving(null);
      void queryClient.invalidateQueries({ queryKey: ["admin"] });
    },
  });
  const own = r.customers_with_own_rules;
  return (
    <Card
      title="Rules for every customer"
      subtitle={own ? `${own} ${own === 1 ? "customer also has a rule" : "customers also have rules"} that staff set on their own page.` : "No customer has a rule of their own set by staff."}
      actions={
        <Button size="sm" variant="secondary" onClick={() => setEditing("new")}>
          <Plus className="size-3.5" aria-hidden /> Add country
        </Button>
      }
      className="p-0 [&>header]:px-4 [&>header]:pt-4"
    >
      {r.rules.length === 0 ? (
        <Empty title="No rules yet">Each customer's own rules decide until you add one.</Empty>
      ) : (
        <Table>
          <thead>
            <tr>
              <Th>Country</Th>
              <Th>Rule</Th>
              <Th>Footer</Th>
              <Th>Reviewed by</Th>
              <Th>
                <span className="sr-only">Change</span>
              </Th>
            </tr>
          </thead>
          <tbody>
            {r.rules.map((p) => (
              <tr key={p.country_code}>
                <Td className="font-mono font-semibold">{p.country_code}</Td>
                <Td className={cx("font-medium", RULE_TONE[p.rule])}>{describe(p)}</Td>
                <Td className="text-small text-muted">
                  <span className="line-clamp-2 max-w-64 break-words">{p.footer_template || "None"}</span>
                </Td>
                <Td className="text-small">{p.reviewed_by || "Nobody yet"}</Td>
                <Td className="whitespace-nowrap">
                  <Button size="sm" variant="secondary" aria-label={`Edit ${p.country_code}`} onClick={() => setEditing(p)}>
                    Edit
                  </Button>{" "}
                  <Button
                    size="sm"
                    variant="danger-ghost"
                    aria-label={`Remove ${p.country_code}`}
                    onClick={() => {
                      remove.reset();
                      setRemoving(p);
                    }}
                  >
                    Remove
                  </Button>
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
      {editing && <RuleDialog policy={editing === "new" ? null : editing} taken={r.rules.map((p) => p.country_code)} onClose={() => setEditing(null)} />}
      {removing && (
        <Confirm title={`Remove the rule for ${removing.country_code}?`} confirmLabel="Remove" busy={remove.isPending} error={remove.error} onClose={() => setRemoving(null)} onConfirm={() => remove.mutate(removing.country_code)}>
          <p>Each customer's own rule decides for {removing.country_code} from now on. Customers without one have their leads there held.</p>
        </Confirm>
      )}
    </Card>
  );
}

function RuleDialog({ policy, taken, onClose }: { policy: Policy | null; taken: string[]; onClose: () => void }) {
  const queryClient = useQueryClient();
  const close = useStable(onClose);
  const [draft, setDraft] = useState(() => draftOf(policy));
  const exists = !policy && taken.includes(draft.code);
  const save = useMutation({
    mutationFn: () => ok(client.PUT("/api/admin/country-rules/{country_code}", { params: { path: { country_code: draft.code } }, body: ruleBody(draft) })),
    onSuccess: () => {
      close();
      void queryClient.invalidateQueries({ queryKey: ["admin"] });
    },
  });
  return (
    <Dialog
      title={policy ? `Rule for ${policy.country_code}` : "Add a country"}
      onClose={close}
      footer={
        <>
          <Button variant="secondary" onClick={close}>
            Cancel
          </Button>
          <Button busy={save.isPending} disabled={draft.code.length !== 2 || exists} onClick={() => save.mutate()}>
            Save
          </Button>
        </>
      }
    >
      <p className="text-small text-muted">It applies to every customer, from each lead's next step.</p>
      <RuleFields draft={draft} onChange={setDraft} fixed={Boolean(policy)} />
      {exists && <Callout tone="attention">{draft.code} already has a rule: edit it in the list.</Callout>}
      <Problem error={save.error} />
    </Dialog>
  );
}

/** The API works out the effect of saved rules only, so this is read after a change. */
function SavedEffect() {
  const [shown, setShown] = useState(false);
  return (
    <Card title="What the saved rules do now" subtitle="The leads each customer would have held, and the approved emails that would be cancelled, at their next step.">
      {shown ? (
        <PlatformImpact forced={false} />
      ) : (
        <Button variant="secondary" onClick={() => setShown(true)}>
          Check every customer
        </Button>
      )}
    </Card>
  );
}
