import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Ban, Globe2, Plus, UserX } from "lucide-react";
import { useState, type ReactNode } from "react";
import { client, ok, type Schemas } from "../api/client";
import { Button, Callout, Card, Confirm, Empty, Field, Input, PageHeader, Problem, QueryState, SaveNote, Select, Table, Tabs, Td, Textarea, Th } from "../ui/compat";
import { cx } from "../lib/cx";
import { words } from "../lib/format";
import { useNoCountryRules } from "../lib/setup";
import { useKind, useSay, useWhen } from "../lib/words";
import { Section } from "../ui/sections";
import { PrivacyGuide } from "./SeekerGuides";

type Policy = Schemas["PolicyOut"];
type Tab = "policies" | "suppressions" | "forget";

const RULES: [Policy["rule"], string][] = [
  ["allow", "Allow"],
  ["allow_with_footer", "Allow with footer"],
  ["consent_required", "Consent required"],
  ["block", "Block"],
];
const SOURCES: [string, string][] = [
  ["operator_given", "Given by you"],
  ["publicly_published", "Published by them"],
  ["api_database", "A business directory"],
  ["pattern_inferred", "Guessed from the company's format"],
  ["referral", "A referral"],
];
const RULE_TONE: Record<string, string> = {
  allow: "text-good",
  allow_with_footer: "text-primary",
  consent_required: "text-attention",
  block: "text-error",
};

export function CompliancePage() {
  const noRules = useNoCountryRules();
  const say = useSay();
  const kind = useKind();
  const [tab, setTab] = useState<Tab>("policies");
  const suppressions = useQuery({ queryKey: ["suppressions"], queryFn: () => ok(client.GET("/api/settings/suppressions")) });
  return (
    <>
      <PageHeader title="Policies and privacy" subtitle={say("Where cold email is allowed and with what footer, who must never be contacted, and erasure on request.", noRules ? "Who is never contacted, and what your pages show." : "Where a first note is allowed and with what footer, who must never be contacted, and erasure on request.")} />
      <PrivacyGuide listed={suppressions.data?.length} onAdd={() => setTab("suppressions")} />
      {kind === "job_seeker" && <ProofPrivacy />}
      <Tabs
        label="Policies and privacy"
        tour="compliance-tabs"
        value={tab}
        onChange={setTab}
        tabs={[
          [
            "policies",
            <>
              <Globe2 className="size-3.5" aria-hidden /> Country rules
            </>,
          ],
          [
            "suppressions",
            <>
              <Ban className="size-3.5" aria-hidden /> Do not contact{suppressions.data?.length ? ` (${suppressions.data.length})` : ""}
            </>,
          ],
          [
            "forget",
            <>
              <UserX className="size-3.5" aria-hidden /> Forget a person
            </>,
          ],
        ]}
      >
        {tab === "policies" && (
          <div className="space-y-4">
            <RulesSwitch />
            {noRules ? (
              <Section id="country-rules" tour="compliance-unused" title="Country rules (not used)" summary="Nothing here applies while country rules are off." defaultOpen={false}>
                <Policies />
              </Section>
            ) : (
              <Policies />
            )}
          </div>
        )}
        {tab === "suppressions" && <Suppressions />}
        {tab === "forget" && <Forget />}
      </Tabs>
    </>
  );
}

/** What a job seeker's public pages show and keep, and how to take one down. */
function ProofPrivacy() {
  return (
    <Card tour="compliance-proof-pages" title="Your proof-of-work pages" className="mb-5">
      <ul className="list-disc space-y-1.5 pl-5 text-body text-ink-2">
        <li>A page shows your name and headline, what you noticed about the company, where you have done this, the plain facts you left on, and your own links.</li>
        <li>It goes live only when you approve its note. Then anyone with the address can open it, with no sign-in.</li>
        <li>It asks search engines not to list it.</li>
        <li>It sets no cookies and stores no details about visitors. It only counts views.</li>
        <li>
          To take one down, open the company under{" "}
          <Link to="/leads" className="font-semibold text-primary underline underline-offset-4">
            Companies
          </Link>{" "}
          and press <strong className="font-semibold text-ink">Take it down</strong>. Its address stops working for good.
        </li>
      </ul>
    </Card>
  );
}

// ------------------------------------------------------------------ country rules

/** The holds a country rule can cause. */
const RULE_HOLDS = ["country_unknown", "consent_required", "entity_unknown", "needs_operator"];

/** The workspace-wide switch for country rules, and releasing the leads they were holding. */
function RulesSwitch() {
  const say = useSay();
  const queryClient = useQueryClient();
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")) });
  const [confirming, setConfirming] = useState(false);
  const on = settings.data?.country_rules !== "off_by_workspace" && settings.data?.country_rules !== "off_by_platform";
  const byStaff = settings.data?.country_rules === "off_by_platform"; // only staff can change it
  const flip = useMutation({
    mutationFn: (enabled: boolean) => ok(client.PUT("/api/settings/workspace", { body: { country_policy_enabled: enabled } })),
    onSuccess: () => {
      setConfirming(false);
      void queryClient.invalidateQueries({ queryKey: ["workspace-settings"] });
    },
  });
  const release = useMutation({
    mutationFn: () => ok(client.POST("/api/companies/release-policy-holds")),
    onSuccess: () => {
      for (const key of ["companies", "status", "lead"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
  // A job seeker sees the release button only while something is held that it could release.
  const seeker = useKind() === "job_seeker";
  const status = useQuery({ queryKey: ["status"], queryFn: () => ok(client.GET("/api/status")), enabled: seeker });
  const held = RULE_HOLDS.reduce((n, reason) => n + (status.data?.held?.[reason] ?? 0), 0);
  const releasable = !seeker || held > 0;
  const lastLine = settings.data?.footer_enabled === false ? "Your notes end without a line about not writing again, because it is switched off under Settings, Limits and budget." : "Your notes end with one line that lets the reader ask you not to write again.";
  if (seeker && !settings.data) return settings.isError ? <Problem error={settings.error} /> : null;
  return (
    <Card
      tour="compliance-switch"
      tone={on || byStaff ? undefined : "attention"}
      title={on ? "Country rules are on" : seeker ? "Country rules are off" : byStaff ? "Country rules are not used" : "Country rules are switched off"}
      subtitle={
        on
          ? say("Every lead is checked against its country's rule at each step. You can also skip the rule for a single lead, from its page.", "Every company is checked against its country's rule at each step. A note ends with its country's footer, which may need your postal address. Without one, no note is written to that country.")
          : seeker
            ? `${lastLine} The do-not-contact list still applies.`
          : byStaff
            ? "Outbound has them off for this workspace: no lead is held, blocked or asked for consent because of its country. The do-not-contact list still applies, and emails still use each country's footer below. Ask Outbound if you want the rules on."
            : "No lead is held, blocked or asked for consent because of its country. The do-not-contact list still applies, and footers follow the setting under Settings, Limits."
      }
    >
      <div className={seeker ? "flex flex-wrap items-center gap-3 empty:hidden" : "flex flex-wrap items-center gap-3"}>
        {byStaff ? null : on ? (
          <Button variant="danger-ghost" onClick={() => setConfirming(true)}>
            Switch country rules off…
          </Button>
        ) : (
          <Button busy={flip.isPending} onClick={() => flip.mutate(true)}>
            Switch country rules back on
          </Button>
        )}
        {releasable && (
          <Button variant="secondary" busy={release.isPending} onClick={() => release.mutate()}>
            {say("Release leads the rules no longer hold", "Release companies the rules no longer hold")}
          </Button>
        )}
        {release.data && <span className="text-small text-muted">{release.data.released === 1 ? say("1 lead went on.", "1 company went on.") : `${release.data.released} ${say("leads", "companies")} went on.`}</span>}
        <Problem error={flip.error ?? release.error} />
      </div>
      {confirming && (
        <Confirm title="Switch country rules off for the whole workspace?" confirmLabel="Switch off" busy={flip.isPending} error={flip.error} onClose={() => setConfirming(false)} onConfirm={() => flip.mutate(false)}>
          <p>{say("Leads in countries that require consent or forbid cold email", "Companies in countries that require consent or forbid such notes")} will go ahead. You are responsible for that. The do-not-contact list still applies, and switching back on later holds {say("leads", "companies")} again rather than ending them.</p>
          <p className="mt-2">{say("Leads", "Companies")} already held stay held until you press <em>{say("Release leads the rules no longer hold", "Release companies the rules no longer hold")}</em>.</p>
        </Confirm>
      )}
    </Card>
  );
}

function Policies() {
  const say = useSay();
  const queryClient = useQueryClient();
  const policies = useQuery({ queryKey: ["policies"], queryFn: () => ok(client.GET("/api/settings/policies")) });
  const [code, setCode] = useState("");
  const [newRule, setNewRule] = useState<Policy["rule"]>("block");
  const add = useMutation({
    mutationFn: () => ok(client.PUT("/api/settings/policies/{country_code}", { params: { path: { country_code: code } }, body: { rule: newRule } })),
    onSuccess: () => {
      setCode("");
      void queryClient.invalidateQueries({ queryKey: ["policies"] });
    },
  });
  const exists = (policies.data ?? []).some((p) => p.country_code === code);
  return (
    <Card
      title="Country rules"
      subtitle="Working defaults, not legal advice. Have them reviewed and record who did before automatic sending. A change to the rule, the companies-only box or the footer saves a new version, and each decision records the version it used."
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <Input aria-label="Country code to add" value={code} maxLength={2} onChange={(e) => setCode(e.target.value.toUpperCase().replace(/[^A-Z]/g, ""))} placeholder="FR" className="w-16 font-mono uppercase" />
          <Select aria-label="Rule for the new country" value={newRule} onChange={(e) => setNewRule(e.target.value as Policy["rule"])} className="w-40">
            {RULES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
          <Button size="sm" variant="secondary" busy={add.isPending} disabled={code.length !== 2 || exists} onClick={() => add.mutate()}>
            <Plus className="size-3.5" aria-hidden /> Add country
          </Button>
        </div>
      }
      className="p-0 [&>header]:px-4 [&>header]:pt-4"
    >
      <Problem error={add.error} className="mx-4 mb-3" />
      <QueryState query={policies} shape="table">
        {(rows) =>
          rows.length === 0 ? (
            <Empty title="No country rules yet">Countries without a rule are held until one is added. Add the first rule with the form above.</Empty>
          ) : (
            <div className="relative md:overflow-x-auto">
              {/* On a phone each country is a block: five columns would run off the screen. */}
              <table className="block w-full border-collapse text-left text-body md:table">
                <thead className="hidden md:table-header-group">
                  <tr>
                    <Th>Country</Th>
                    <Th>Rule</Th>
                    <Th>Footer template</Th>
                    <Th>Reviewed by</Th>
                    <Th>
                      <span className="sr-only">Save</span>
                    </Th>
                  </tr>
                </thead>
                <tbody className="block divide-y divide-line md:table-row-group md:divide-y-0">
                  {rows.map((p) => (
                    <PolicyRow key={`${p.country_code}-${p.version}`} policy={p} />
                  ))}
                </tbody>
              </table>
            </div>
          )
        }
      </QueryState>
      <p className="px-4 py-3 text-label text-muted">
        Footer fields: <code className="font-mono">{"{sender_legal_name}"}</code>, <code className="font-mono">{"{postal_address}"}</code>, <code className="font-mono">{"{registration_details}"}</code>, <code className="font-mono">{"{contact_info}"}</code> and <code className="font-mono">{"{data_source}"}</code> (where the address came from). Countries without a rule, and {say("leads", "companies")} with no known country, are held for you. Removing a rule does the same for its {say("leads", "companies")}.
      </p>
    </Card>
  );
}

function PolicyRow({ policy }: { policy: Policy }) {
  const say = useSay();
  const queryClient = useQueryClient();
  const [rule, setRule] = useState(policy.rule);
  const [corporate, setCorporate] = useState(policy.requires_corporate_subscriber);
  const [footer, setFooter] = useState(policy.footer_template ?? "");
  const [reviewer, setReviewer] = useState(policy.reviewed_by ?? "");
  const [sources, setSources] = useState<string[]>(policy.allowed_provenance ?? []);
  const [removing, setRemoving] = useState(false);
  const sourcesChanged = [...sources].sort().join() !== [...(policy.allowed_provenance ?? [])].sort().join();
  const ruleChanged = rule !== policy.rule || corporate !== policy.requires_corporate_subscriber || footer !== (policy.footer_template ?? "") || sourcesChanged;
  const changed = ruleChanged || reviewer !== (policy.reviewed_by ?? "");
  const [savedAs, setSavedAs] = useState("Saved.");
  const save = useMutation({
    mutationFn: () =>
      ok(
        client.PUT("/api/settings/policies/{country_code}", {
          params: { path: { country_code: policy.country_code } },
          body: {
            rule,
            requires_corporate_subscriber: corporate,
            allowed_provenance: sources.length ? (sources as Policy["allowed_provenance"]) : null,
            footer_template: footer.trim() || null,
            reviewed_by: reviewer.trim() || null,
          },
        }),
      ),
    onMutate: () => setSavedAs(ruleChanged ? "Saved as a new version." : "Reviewer saved."),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["policies"] }),
  });
  const remove = useMutation({
    mutationFn: () => ok(client.DELETE("/api/settings/policies/{country_code}", { params: { path: { country_code: policy.country_code } } })),
    onSuccess: () => {
      setRemoving(false);
      void queryClient.invalidateQueries({ queryKey: ["policies"] });
    },
  });
  return (
    <tr className="block space-y-4 p-4 align-top md:table-row md:space-y-0 md:p-0">
      <Cell className="font-mono text-heading font-semibold md:text-body">{policy.country_code}</Cell>
      <Cell label="Rule" className="md:min-w-44">
        <Select aria-label={`Rule for ${policy.country_code}`} value={rule} onChange={(e) => setRule(e.target.value as Policy["rule"])} className={cx("font-medium", RULE_TONE[rule])}>
          {RULES.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </Select>
        <label className="mt-2 flex items-center gap-2 text-small text-muted md:mt-1.5 md:gap-1.5 md:text-label">
          <input type="checkbox" checked={corporate} onChange={(e) => setCorporate(e.target.checked)} className="size-5 accent-[var(--primary)] md:size-3.5" /> Incorporated companies only
        </label>
        <fieldset className="mt-2 md:mt-1.5">
          <legend className="text-small text-muted md:text-label">Only addresses from (none ticked: any)</legend>
          {SOURCES.map(([value, label]) => (
            <label key={value} className="flex items-center gap-2 py-1 text-small text-muted md:gap-1.5 md:py-0 md:text-label">
              <input
                type="checkbox"
                checked={sources.includes(value)}
                onChange={(e) => setSources(e.target.checked ? [...sources, value] : sources.filter((v) => v !== value))}
                className="size-5 accent-[var(--primary)] md:size-3.5"
              />
              {label}
            </label>
          ))}
        </fieldset>
      </Cell>
      <Cell label="Footer template" className="md:min-w-64">
        <Textarea rows={3} aria-label={`Footer for ${policy.country_code}`} value={footer} onChange={(e) => setFooter(e.target.value)} className="font-mono text-label" placeholder={rule === "block" ? "Not used while blocked" : "Footer text with {fields}"} />
      </Cell>
      <Cell label="Reviewed by" className="md:min-w-40">
        <Input aria-label={`Reviewer for ${policy.country_code}`} placeholder="Who checked this?" value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
        <div className="mt-1 font-mono text-label text-muted">version {policy.version}</div>
      </Cell>
      <Cell className="md:whitespace-nowrap">
        <div className="flex flex-wrap items-center gap-2 md:block">
          <Button size="sm" variant={changed ? "primary" : "secondary"} busy={save.isPending} disabled={!changed} onClick={() => save.mutate()}>
            Save
          </Button>
          <Button size="sm" variant="danger-ghost" className="md:mt-2" onClick={() => setRemoving(true)}>
            Remove
          </Button>
        </div>
        <div className="mt-1 max-w-48">
          <SaveNote mutation={save} done={savedAs} />
        </div>
        {removing && (
          <Confirm title={`Remove the rule for ${policy.country_code}?`} confirmLabel="Remove" busy={remove.isPending} error={remove.error} onClose={() => setRemoving(false)} onConfirm={() => remove.mutate()}>
            <p>{say("Leads", "Companies")} in {policy.country_code} will then be held for you at their next step, because there is no rule to decide by. The change is recorded.</p>
          </Confirm>
        )}
      </Cell>
    </tr>
  );
}

/** A cell that is a table cell from a tablet up and a labelled block on a phone. */
function Cell({ label, className, children }: { label?: string; className?: string; children: ReactNode }) {
  return (
    <td className={cx("block md:table-cell md:border-b md:border-line md:px-4 md:py-3 md:align-top", className)}>
      {label && <div className="mb-1 text-label font-semibold tracking-wide text-faint uppercase md:hidden">{label}</div>}
      {children}
    </td>
  );
}

// ------------------------------------------------------------------ do not contact

function Suppressions() {
  const when = useWhen();
  const say = useSay();
  const queryClient = useQueryClient();
  const entries = useQuery({ queryKey: ["suppressions"], queryFn: () => ok(client.GET("/api/settings/suppressions")) });
  const [kind, setKind] = useState<"email" | "domain">("email");
  const [value, setValue] = useState("");
  const [asking, setAsking] = useState(false);
  const add = useMutation({
    mutationFn: () => ok(client.POST("/api/settings/suppressions", { body: { kind, value: value.trim(), reason: "manual" } })),
    onSuccess: () => {
      setValue("");
      setAsking(false);
      void queryClient.invalidateQueries({ queryKey: ["suppressions"] });
    },
  });
  const valid = kind === "email" ? /.+@.+\..+/.test(value.trim()) : /^[^\s@]+\.[^\s@]+$/.test(value.trim());
  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
      <Card title="Do not contact" subtitle={say("Anything on this list is never added and never emailed. Entries cannot be removed.", "Anything on this list is never added and never written to. Entries cannot be removed.")} className="p-0 [&>header]:px-4 [&>header]:pt-4">
        <QueryState query={entries} shape="table">
          {(rows) =>
            rows.length === 0 ? (
              <Empty title="Nobody is on the list yet">Add an address or domain above to stop all contact with it. Opt-outs found in replies are added here automatically.</Empty>
            ) : (
              <Table>
                <thead>
                  <tr>
                    <Th>Kind</Th>
                    <Th>Fingerprint</Th>
                    <Th>Reason</Th>
                    <Th>Added</Th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((e) => (
                    <tr key={e.fingerprint + e.kind}>
                      <Td className="text-small">{e.kind === "email" ? "Address" : "Domain"}</Td>
                      <Td className="font-mono text-label">{e.fingerprint}…</Td>
                      <Td className="text-small">{words(e.reason)}</Td>
                      <Td className="whitespace-nowrap text-small text-muted">{when(e.created_at)}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )
          }
        </QueryState>
      </Card>
      <Card title="Add to the list" className="h-fit">
        <div className="space-y-3">
          <Field label="Kind">
            <Select value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
              <option value="email">One address</option>
              <option value="domain">A whole domain</option>
            </Select>
          </Field>
          <Field label={kind === "email" ? "Address" : "Domain"}>
            <Input value={value} onChange={(e) => setValue(e.target.value)} placeholder={kind === "email" ? "name@company.com" : "company.com"} className="font-mono" />
          </Field>
          <Button busy={add.isPending} disabled={!valid} onClick={() => setAsking(true)}>
            <Ban className="size-3.5" aria-hidden /> Add
          </Button>
          <p className="text-label text-muted">The value is kept only as a one-way fingerprint. A fingerprint of a guessable address can still be tested, so treat the list as sensitive.</p>
        </div>
      </Card>
      {asking && (
        <Confirm title={`Never contact ${value.trim()}?`} confirmLabel="Add to the list" busy={add.isPending} error={add.error} onClose={() => setAsking(false)} onConfirm={() => add.mutate()}>
          <p>It cannot be removed from the list afterwards.</p>
        </Confirm>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ erasure

/** Erase one person on request: suppress the address for good and remove what identifies them. */
function Forget() {
  const say = useSay();
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [asking, setAsking] = useState(false);
  const forget = useMutation({
    mutationFn: () => ok(client.POST("/api/privacy/forget", { body: { email: email.trim() } })),
    onSuccess: () => {
      setAsking(false);
      for (const key of ["suppressions", "companies", "lead", "review", "status"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
  const result = forget.data;
  return (
    <Card title="Forget a person" subtitle="For someone who asks to be erased." className="max-w-3xl">
      <ul className="mb-4 list-disc space-y-1 pl-4 text-small text-muted">
        <li>Their address goes on the do-not-contact list for good.</li>
        <li>Their unsent {say("emails", "notes")} are cancelled, and drafts waiting in your mailbox are deleted.</li>
        <li>Their name, title and address are removed from this system. Counts and costs are kept.</li>
      </ul>
      <div className="flex flex-wrap items-end gap-3">
        <Field label="Email address" className="min-w-72 flex-1">
          <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} className="font-mono" />
        </Field>
        <Button variant="danger" disabled={!/.+@.+\..+/.test(email.trim())} onClick={() => setAsking(true)}>
          <UserX className="size-3.5" aria-hidden /> Forget this address…
        </Button>
      </div>
      {result && (
        <Callout tone={result.drafts_left.length ? "attention" : "good"} className="mt-4">
          {result.found ? "Done." : "That address was not in the system, but it is now on the do-not-contact list."} {result.messages_cancelled} unsent {say("email(s)", "note(s)")} cancelled, {result.drafts_deleted} draft(s) deleted.
          {result.drafts_left.length > 0 && ` The mailbox could not delete ${result.drafts_left.length} draft(s): remove them from the Drafts folder by hand.`}
        </Callout>
      )}
      {asking && (
        <Confirm title={`Erase ${email.trim()}?`} confirmLabel="Forget permanently" busy={forget.isPending} error={forget.error} onClose={() => setAsking(false)} onConfirm={() => forget.mutate()}>
          <p>Everything identifying this person is removed and they are never contacted again. This cannot be undone.</p>
        </Confirm>
      )}
    </Card>
  );
}
