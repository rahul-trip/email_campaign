import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { ChevronRight, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { useCurrent } from "../app/session";
import { words as plainWords } from "../lib/format";
import { useSay, useWhen } from "../lib/words";
import { Block, Button, buttonClass, Empty, ErrorState } from "../ui/core";
import { Field, Input, Textarea } from "../ui/form";
import { FilterPill } from "../ui/nav";
import { Notice } from "../ui/Notice";
import { ConfirmDialog, useToast } from "../ui/overlay";
import { PoliciesBody } from "./compliance/Policies";
import { SettingsLayout } from "./settings/nav";
import { Panel, Problem, Rows, useAdmin, useViewing } from "./settings/parts";

type Entry = Schemas["SuppressionOut"];
type Reason = Entry["reason"];

const REASONS: { value: Reason; label: string }[] = [
  { value: "opt_out", label: "Opted out by reply" },
  { value: "hard_bounce", label: "Hard bounce" },
  { value: "manual", label: "Added by you" },
  { value: "complaint", label: "Complaint" },
  { value: "forget", label: "Erased on request" },
];
const REASON_LABEL = Object.fromEntries(REASONS.map((r) => [r.value, r.label])) as { [key in Reason]: string };

const EMAIL = /^[^\s@,;]+@[^\s@,;]+\.[^\s@,;]+$/;
const DOMAIN = /^[^\s@,;/]+\.[^\s@,;/]+$/;
/** Everything in the text that is an address or a domain, one of each, in order; anything else is returned apart. */
function parseEntries(text: string): { good: { kind: "email" | "domain"; value: string }[]; bad: string[] } {
  const seen = new Set<string>();
  const good: { kind: "email" | "domain"; value: string }[] = [];
  const bad: string[] = [];
  for (const raw of text.split(/[\n,;]+/)) {
    const value = raw.trim().replace(/^"|"$/g, "").toLowerCase();
    if (!value || seen.has(value)) continue;
    seen.add(value);
    if (EMAIL.test(value)) good.push({ kind: "email", value });
    else if (DOMAIN.test(value)) good.push({ kind: "domain", value });
    else bad.push(raw.trim());
  }
  return { good, bad };
}

export function CompliancePage() {
  const say = useSay();
  const admin = useAdmin();
  const viewing = useViewing();
  const { view } = useSearch({ strict: false }) as { view?: string };
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")) });
  // The Policies page exists only while the country rules apply (staff switch them on; decision 47).
  // Asked for while they do not, it falls back to Do not contact.
  if (view === "policies" && settings.data && settings.data.country_rules !== "on") {
    return (
      <SettingsLayout active="dnc" subtitle="Who is never contacted.">
        <Notice tone="warn" title="Country rules are off for this workspace">There are no country rules to show here.</Notice>
        <DoNotContact />
      </SettingsLayout>
    );
  }
  if (view === "policies" && settings.data?.country_rules === "on") {
    return (
      <SettingsLayout active="policies" subtitle="Country rules decide who may be emailed and which footer each email carries. A lawyer should review each one.">
        <PoliciesBody can={admin && !viewing} />
      </SettingsLayout>
    );
  }
  return (
    <SettingsLayout active="dnc" subtitle={say("Who is never contacted, what happens when someone opts out, and erasure on request.", "Who is never written to, what happens when someone says no, and erasure on request.")}>
      <DoNotContact />
      <OptOutHandling />
      <DataRequests />
      <ProofPages />
      <CountryRules />
    </SettingsLayout>
  );
}

// ------------------------------------------------------------------ the list

function DoNotContact() {
  const viewing = useViewing();
  const when = useWhen();
  const toast = useToast();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { reason: picked } = useSearch({ strict: false }) as { reason?: string };
  const file = useRef<HTMLInputElement>(null);
  const entries = useQuery({ queryKey: ["suppressions"], queryFn: () => ok(client.GET("/api/settings/suppressions")) });
  const [adding, setAdding] = useState(false);
  const [text, setText] = useState("");
  const [ready, setReady] = useState<ReturnType<typeof parseEntries> | null>(null);
  // Admins and members both add entries (the server allows it); staff looking in only read.
  const can = !viewing;
  const add = useMutation({
    mutationFn: async (items: { kind: "email" | "domain"; value: string }[]) => {
      let added = 0;
      for (const item of items) {
        await ok(client.POST("/api/settings/suppressions", { body: { kind: item.kind, value: item.value, reason: "manual" } }));
        added += 1;
      }
      return added;
    },
    onSuccess: (added) => {
      setReady(null);
      setText("");
      setAdding(false);
      void queryClient.invalidateQueries({ queryKey: ["suppressions"] });
      toast({ message: `${added} added to Do not contact.` });
    },
    onError: () => void queryClient.invalidateQueries({ queryKey: ["suppressions"] }),
  });
  const rows = entries.data ?? [];
  const counts = (r: Reason) => rows.filter((e) => e.reason === r).length;
  const domains = rows.filter((e) => e.kind === "domain").length;
  const active = REASONS.some((r) => r.value === picked) ? (picked as Reason) : null;
  const shown = active ? rows.filter((e) => e.reason === active) : rows;
  const pick = (r: Reason | null) => void navigate({ to: "/compliance", search: r ? { reason: r } : {}, replace: true });
  const review = () => {
    const parsed = parseEntries(text);
    if (parsed.good.length === 0) toast({ tone: "error", message: "Nothing that looks like an address or a domain. Use name@company.com or company.com, one per line." });
    else setReady(parsed);
  };
  return (
    <Panel
      title="Do not contact"
      subtitle={entries.data ? `${domains} ${domains === 1 ? "domain" : "domains"} · ${rows.length - domains} ${rows.length - domains === 1 ? "address" : "addresses"}. Anyone here is never added and never written to.` : undefined}
      actions={
        can && (
          <>
            <Button variant="secondary" onClick={() => file.current?.click()}>
              <Upload className="size-4" aria-hidden /> Upload CSV
            </Button>
            <Button variant="primary" onClick={() => setAdding((v) => !v)} aria-expanded={adding}>
              Add addresses or domains
            </Button>
            <input
              ref={file}
              type="file"
              accept=".csv,text/csv,text/plain"
              aria-label="CSV of addresses or domains"
              className="sr-only"
              onChange={(e) => {
                const f = e.target.files?.[0];
                e.target.value = "";
                if (!f) return;
                void f.text().then((t) => {
                  const parsed = parseEntries(t);
                  if (parsed.good.length === 0) toast({ tone: "error", message: "That file has no addresses or domains in it." });
                  else setReady(parsed);
                });
              }}
            />
          </>
        )
      }
    >
      {viewing && <Notice tone="info" title="Read-only access" className="mb-4">You are looking into this workspace from Outbound. You can read the list; nothing can be added.</Notice>}
      {adding && can && (
        <form
          className="mb-4 space-y-3 rounded-xl border border-line-strong bg-surface-2 p-4"
          onSubmit={(e) => {
            e.preventDefault();
            review();
          }}
        >
          <Field label="Addresses or domains" hint="One per line, or separated by commas. name@company.com blocks one address; company.com blocks the whole domain.">
            {(p) => <Textarea {...p} rows={4} value={text} onChange={(e) => setText(e.target.value)} placeholder={"name@company.com\ncompany.com"} className="font-mono" />}
          </Field>
          <div className="flex gap-2">
            <Button type="submit" variant="secondary" disabled={!text.trim()} disabledReason="Type an address or a domain first.">
              Review the list
            </Button>
            <Button variant="tertiary" onClick={() => setAdding(false)}>
              Cancel
            </Button>
          </div>
        </form>
      )}
      {entries.isError ? (
        <ErrorState onRetry={() => void entries.refetch()} />
      ) : !entries.data ? (
        <Block className="h-48" />
      ) : rows.length === 0 ? (
        <Empty title="Nobody is on the list yet">An address or a domain on this list is never contacted. People who reply with a no are added here automatically.</Empty>
      ) : (
        <>
          <div role="group" aria-label="Filter by reason" className="mb-3 flex flex-wrap gap-2">
            <FilterPill label="All" count={rows.length} selected={active === null} onToggle={() => pick(null)} />
            {REASONS.map((r) => (
              <FilterPill key={r.value} label={r.label} count={counts(r.value)} selected={active === r.value} onToggle={() => pick(active === r.value ? null : r.value)} />
            ))}
          </div>
          <div className="relative overflow-x-auto rounded-xl border border-line">
            <table className="w-full text-body">
              <thead className="bg-surface-2 text-left text-small text-muted">
                <tr>
                  <th className="px-4 py-2 font-semibold">Type</th>
                  <th className="px-4 py-2 font-semibold">Entry</th>
                  <th className="px-4 py-2 font-semibold">Reason</th>
                  <th className="px-4 py-2 font-semibold">Added</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((e) => (
                  <tr key={e.fingerprint + e.kind} className="border-t border-line">
                    <td className="px-4 py-2 text-ink">{e.kind === "email" ? "Address" : e.kind === "linkedin" ? "LinkedIn profile" : "Domain"}</td>
                    <td className="px-4 py-2 font-mono text-small text-ink-2" title="Kept as a one-way fingerprint, not as text">
                      {e.fingerprint}…
                    </td>
                    <td className="px-4 py-2 text-ink">{REASON_LABEL[e.reason] ?? plainWords(e.reason)}</td>
                    <td className="px-4 py-2 whitespace-nowrap text-muted">{when(e.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-small text-muted">Each entry is kept only as a one-way fingerprint, so nobody can read the list back. Entries are permanent: that is what makes the promise safe to keep.</p>
        </>
      )}
      <ConfirmDialog
        open={ready !== null}
        title={`Never contact ${ready?.good.length ?? 0} ${ready?.good.length === 1 ? "entry" : "entries"}?`}
        confirmLabel="Add to Do not contact"
        busy={add.isPending}
        onCancel={() => {
          setReady(null);
          add.reset();
        }}
        onConfirm={() => ready && add.mutate(ready.good)}
      >
        <p>Added entries cannot be removed afterwards.</p>
        {ready && ready.bad.length > 0 && <p className="mt-2 text-small text-attention">Skipped, because they are not an address or a domain: {ready.bad.slice(0, 5).join(", ")}{ready.bad.length > 5 ? ` and ${ready.bad.length - 5} more` : ""}.</p>}
        <Problem error={add.error} className="mt-3" />
      </ConfirmDialog>
    </Panel>
  );
}

// ------------------------------------------------------------------ automatic handling

function OptOutHandling() {
  const say = useSay();
  return (
    <Panel title="Automatic opt-out handling" subtitle="Always on, for every list below. It reads every connected mailbox's inbox, so nobody has to remember to add these.">
      <Rows>
        <li className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <span className="text-body text-ink">Replies saying no or unsubscribe are added to Do not contact</span>
        </li>
        <li className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <span className="text-body text-ink">Hard bounces mark the address invalid, so it is not tried again</span>
        </li>
        <li className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
          <span className="text-body text-ink">{say("Anyone on the list is checked again right before every draft", "Anyone on the list is checked again right before every note is drafted")}</span>
        </li>
      </Rows>
    </Panel>
  );
}

// ------------------------------------------------------------------ data requests

function DataRequests() {
  const admin = useAdmin();
  const viewing = useViewing();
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
  const valid = /.+@.+\..+/.test(email.trim());
  const can = admin && !viewing;
  return (
    <Panel title="Data requests" subtitle="When someone asks to be erased. People can also ask on their own from the public Remove my data page; that request is confirmed by email.">
      {can ? (
        <>
          <ul className="mb-4 list-disc space-y-1 pl-5 text-small text-muted">
            <li>Their address goes on Do not contact for good.</li>
            <li>Their unsent {say("emails", "notes")} are cancelled, and drafts waiting in your mailbox are deleted.</li>
            <li>Their name, title and address are removed from this system. Counts and costs are kept.</li>
          </ul>
          <form
            className="flex flex-wrap items-start gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (valid) setAsking(true);
            }}
          >
            <Field label="Their email address" className="min-w-64 flex-1">{(p) => <Input {...p} type="email" value={email} onChange={(e) => setEmail(e.target.value)} className="font-mono" />}</Field>
            <div className="pt-6">
              <Button type="submit" variant="danger" disabled={!valid} disabledReason="Fill in the required fields first.">
                Erase this person
              </Button>
            </div>
          </form>
        </>
      ) : (
        <p className="text-body text-muted">{viewing ? "Read-only access: nobody can be erased from here." : "Members can add to Do not contact; only workspace admins erase people. Ask one of them."}</p>
      )}
      {result && (
        <Notice tone={result.drafts_left.length ? "warn" : "good"} title={result.found ? "Done" : "That address was not in the system, but it is now on Do not contact"} className="mt-4">
          {result.messages_cancelled} unsent {result.messages_cancelled === 1 ? say("email", "note") : say("emails", "notes")} cancelled, {result.drafts_deleted} {result.drafts_deleted === 1 ? "draft" : "drafts"} deleted.
          {result.drafts_left.length > 0 && ` The mailbox could not delete ${result.drafts_left.length}: remove them from the Drafts folder by hand.`}
        </Notice>
      )}
      <ConfirmDialog open={asking} danger title={`Erase ${email.trim()}?`} confirmLabel="Erase permanently" busy={forget.isPending} onCancel={() => setAsking(false)} onConfirm={() => forget.mutate()}>
        Everything identifying this person is removed and they are never contacted again. This cannot be undone.
        <Problem error={forget.error} className="mt-3" />
      </ConfirmDialog>
    </Panel>
  );
}

// ------------------------------------------------------------------ a job seeker's public pages

function ProofPages() {
  const seeker = useCurrent().workspace.kind === "job_seeker";
  if (!seeker) return null;
  return (
    <Panel title="Your proof-of-work pages" subtitle="What a public page shows and keeps.">
      <ul className="list-disc space-y-1.5 pl-5 text-body text-ink-2">
        <li>A page shows your name and headline, what you noticed about the company, where you have done this, the plain facts you left on, and your own links.</li>
        <li>It goes live only when you approve its note. Then anyone with the address can open it, with no sign-in.</li>
        <li>It asks search engines not to list it, sets no cookies and stores no details about visitors. It only counts views.</li>
        <li>
          To take one down, open the company under{" "}
          <Link to="/leads" className="font-semibold text-ink underline underline-offset-4 hover:text-primary">
            Companies
          </Link>{" "}
          and press <strong className="font-semibold text-ink">Take it down</strong>. Its address stops working for good.
        </li>
      </ul>
    </Panel>
  );
}

// ------------------------------------------------------------------ country rules

/**
 * One row about the country rules. Off by Outbound (the default): nothing at all. Off by the
 * workspace: say so and offer to switch them back on. On: point to Policies & privacy.
 */
function CountryRules() {
  const admin = useAdmin();
  const viewing = useViewing();
  const say = useSay();
  const toast = useToast();
  const queryClient = useQueryClient();
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")) });
  const state = settings.data?.country_rules;
  const can = admin && !viewing;
  const flip = useMutation({
    mutationFn: (enabled: boolean) => ok(client.PUT("/api/settings/workspace", { body: { country_policy_enabled: enabled } })),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["workspace-settings"] }),
  });
  const release = useMutation({
    mutationFn: () => ok(client.POST("/api/companies/release-policy-holds")),
    onSuccess: (r) => {
      for (const key of ["companies", "status", "lead"]) void queryClient.invalidateQueries({ queryKey: [key] });
      toast({ message: r.released === 1 ? `1 ${say("account", "company")} went on.` : `${r.released} ${say("accounts", "companies")} went on.` });
    },
  });
  if (settings.isError) return <ErrorState onRetry={() => void settings.refetch()} />;
  if (!settings.data) return <Block className="h-14" />;
  if (state === "off_by_platform") return null;
  if (state === "on") {
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface px-4 py-3">
        <div className="min-w-0">
          <div className="text-body font-semibold text-ink">Country rules — on</div>
          <p className="text-small text-muted">Each {say("account", "company")} is checked against its country's rule at every step.</p>
        </div>
        <Link to="/compliance" search={{ view: "policies" }} className={buttonClass("secondary", "sm")}>
          Policies & privacy <ChevronRight className="size-4" aria-hidden />
        </Link>
      </div>
    );
  }
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface px-4 py-3">
      <div className="min-w-0">
        <div className="text-body font-semibold text-ink">Country rules — off for this workspace</div>
        <p className="text-small text-muted">No {say("account", "company")} is held or blocked because of its country. Do not contact still applies, and footers follow Sending limits.</p>
      </div>
      {can && (
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" busy={release.isPending} onClick={() => release.mutate()}>
            Release {say("accounts", "companies")} still held
          </Button>
          <Button variant="secondary" size="sm" busy={flip.isPending} onClick={() => flip.mutate(true)}>
            Switch back on
          </Button>
        </div>
      )}
      <Problem error={flip.error ?? release.error} className="basis-full" />
    </div>
  );
}
