import { useMutation } from "@tanstack/react-query";
import { useLocation } from "@tanstack/react-router";
import { useTrack } from "../../lib/track";
import { A } from "../../mode/dictionary";
import { ExternalLink, MoreHorizontal } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type ReactNode } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { emailKind } from "../../lib/cards";
import { ago } from "../../lib/format";
import { serviceName } from "../../lib/status";
import { useKind } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { StatusBadge } from "../../ui/badges";
import { Button, Empty } from "../../ui/core";
import { ChipToggle, Field, Input, Segmented, Select, Textarea } from "../../ui/form";
import { Notice } from "../../ui/Notice";
import { personHash, PersonLinks } from "../../ui/Connections";
import { ConfirmDialog, useToast } from "../../ui/overlay";
import { privacyResult, problemText, useAct } from "./act";
import type { Company } from "./data";

type Contact = Schemas["ContactOut"];
type Email = Schemas["EmailOut"];
type Reach = NonNullable<Schemas["FindPeopleIn"]["reach"]>;
const WORKABLE = new Set(["candidate", "active"]);
const PROVEN = new Set(["valid", "catch_all_resolved"]);
const BASES: [Schemas["ConsentBasis"], string][] = [
  ["express", "They agreed to be contacted"],
  ["conspicuous_publication", "Address published openly"],
  ["voluntary_disclosure", "They gave you the address"],
  ["existing_relationship", "Existing business relationship"],
];

const primaryEmail = (c: Contact): Email | undefined => c.emails.find((x) => x.is_primary) ?? c.emails[0];

/** One address's status: Verified, Needs check, Invalid or Check skipped. */
function AddressPill({ email: e }: { email: Email }) {
  if (e.verification_skipped) return <StatusBadge kind="check" label="Check skipped" />;
  const k = emailKind(e.status);
  return <StatusBadge kind={k} label={k === "verified" ? "Verified" : k === "fail" ? "Invalid" : "Needs check"} />;
}

type Confirming = { title: string; body: string; label: string; danger?: boolean; key: string; run: () => Promise<unknown>; done: string | (() => string); after?: (result: unknown) => void };

/**
 * Everyone found at this company, each with their addresses and a More menu to correct them.
 * People who work elsewhere are listed apart. Below: check who still works here, find more by role, add someone you know.
 */
export function PeopleCard({ company, contacts, readOnly, liveRecipient }: { company: Company; contacts: Contact[]; readOnly: boolean; liveRecipient?: string | null }) {
  const { words } = useMode();
  const act = useAct();
  const [confirming, setConfirming] = useState<Confirming | null>(null);
  const here = contacts.filter((c) => c.status !== "not_here");
  const away = contacts.filter((c) => c.status === "not_here");
  // What the last "do not contact" did, kept on the card: a toast would be gone before a leftover draft is removed.
  const [suppressed, setSuppressed] = useState<{ name: string; text: string; left: boolean } | null>(null);
  const record = words.record.toLowerCase();
  const confirm = async () => {
    if (!confirming) return;
    if (await act.run(confirming.key, confirming.run, { done: confirming.done, after: confirming.after })) setConfirming(null);
  };
  let checked = "Checked who works here.";
  const person = (c: Contact) => <Person key={c.id} contact={c} company={company} readOnly={readOnly} act={act} ask={setConfirming} writtenTo={c.id === liveRecipient} onSuppressed={setSuppressed} />;
  return (
    <div>
      {suppressed && (
        <Notice tone={suppressed.left ? "warn" : "good"} title={`${suppressed.name} is on the do-not-contact list`} className="mb-4">
          {suppressed.text}
        </Notice>
      )}
      {here.length === 0 ? (
        <Empty title="No people yet">Research looks for people on the company's site. Find more by role below, or add someone you know.</Empty>
      ) : (
        <ul className="divide-y divide-line">{here.map(person)}</ul>
      )}
      {away.length > 0 && (
        <details className="mt-3">
          <summary className="min-h-8 cursor-pointer text-small text-muted">{away.length} found who work elsewhere (set aside, never written to)</summary>
          <ul className="mt-2 divide-y divide-line">{away.map(person)}</ul>
        </details>
      )}
      {!readOnly && (
        <div className="mt-4 space-y-3 border-t border-line pt-4">
          <Button
            variant="secondary"
            className="w-full"
            busy={act.is("check-people")}
            onClick={() =>
              setConfirming({
                key: "check-people",
                title: "Check who still works here?",
                body: `Each person's public profile is looked up again to see whether they still work at ${company.name ?? company.domain}. This uses AI credits for each person checked. Anyone who has left is set aside and never written to.`,
                label: "Check, using credits",
                done: () => checked,
                run: () => ok(client.POST("/api/companies/{company_id}/check-people", { params: { path: { company_id: company.id } } })),
                after: (r) => {
                  const c = r as Schemas["PeopleCheckOut"];
                  checked = c.checked ? `Checked ${c.checked}: ${c.works_here} work here, ${c.not_here} set aside, ${c.unsure} still unsure.` : "Nobody to check.";
                },
              })
            }
          >
            Check who works here
          </Button>
          <FindMore company={company} />
          <AddPerson company={company} />
        </div>
      )}
      <ConfirmDialog open={!!confirming} danger={confirming?.danger} title={confirming?.title ?? ""} confirmLabel={confirming?.label ?? "Confirm"} busy={!!confirming && act.is(confirming.key)} onCancel={() => setConfirming(null)} onConfirm={() => void confirm()}>
        {confirming?.body.replaceAll("{record}", record)}
      </ConfirmDialog>
    </div>
  );
}

type Act = ReturnType<typeof useAct>;

function Person({ contact: c, company, readOnly, act, ask, writtenTo, onSuppressed }: { contact: Contact; company: Company; readOnly: boolean; act: Act; ask: (c: Confirming) => void; writtenTo: boolean; onSuppressed: (r: { name: string; text: string; left: boolean }) => void }) {
  const { words } = useMode();
  const kind = useKind();
  const [panel, setPanel] = useState<null | "edit" | "consent" | "skip">(null);
  // Opened from a link to this person (`#person-{id}`): brought into view and marked.
  const linkedTo = useLocation({ select: (l) => l.hash }) === personHash(c.id);
  const row = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (linkedTo) row.current?.scrollIntoView({ block: "center" });
  }, [linkedTo]);
  const name = c.full_name ?? words.contact;
  const email = primaryEmail(c);
  const cid = { params: { path: { contact_id: c.id } } };
  const record = words.record.toLowerCase();
  const workable = WORKABLE.has(c.status);
  const unconfirmed = c.status === "unconfirmed";
  const away = c.status === "not_here";
  const optedOut = c.status === "opted_out";
  const forgotten = c.status === "forgotten"; // erased: nothing is left to change
  const addresses = [...c.emails].sort((x, y) => Number(y.is_primary) - Number(x.is_primary));
  const items: (MenuItem | "divider")[] = [
    { label: "Edit person", onSelect: () => setPanel("edit") },
    ...(away
      ? []
      : [
          {
            label: "Doesn't work here",
            onSelect: () =>
              ask({ key: `${c.id}:not-here`, title: `${name} doesn't work here?`, body: `They are set aside and never written to from this ${record}. Anything unsent to them is cancelled, and the next person in line is used.`, label: "They don't work here", done: `${name} set aside.`, run: () => ok(client.POST("/api/contacts/{contact_id}/not-here", { ...cid, body: { note: "" } })) }),
          },
        ]),
    ...(!writtenTo && workable
      ? [
          {
            label: "Write to this person instead",
            onSelect: () =>
              ask({
                key: `${c.id}:recipient`,
                title: `Write to ${name} instead?`,
                body: `They are put first. ${A(words.message.toLowerCase())} waiting for review (or approved and not yet in your mailbox) is cancelled, and the ${record} goes back to the address step, which reuses an address it already has before paying for a new one.`,
                label: "Write to them",
                done: `${name} is now the one written to.`,
                run: () => ok(client.POST("/api/companies/{company_id}/change-recipient", { params: { path: { company_id: company.id } }, body: { contact_id: c.id } })),
              }),
          },
        ]
      : []),
    c.linkedin_url
      ? {
          label: "Remove LinkedIn",
          onSelect: () => {
            const before = c.linkedin_url;
            void act.run(`${c.id}:li`, () => ok(client.PATCH("/api/contacts/{contact_id}", { ...cid, body: { linkedin_url: "" } })), {
              done: "LinkedIn profile removed.",
              undo: () => ok(client.PATCH("/api/contacts/{contact_id}", { ...cid, body: { linkedin_url: before } })),
            });
          },
        }
      : {
          label: "Find LinkedIn",
          onSelect: () => {
            let found = false;
            void act.run(`${c.id}:li`, () => ok(client.POST("/api/contacts/{contact_id}/find-linkedin", cid)), {
              after: (r) => (found = Boolean((r as Schemas["LinkedInOut"]).url)),
              done: () => (found ? "LinkedIn profile found." : "No clear match found: add it by hand under Edit person."),
            });
          },
        },
    { label: "Record consent", onSelect: () => setPanel("consent") },
    ...(email?.email
      ? email.verification_skipped
        ? [{ label: "Check it again", onSelect: () => void act.run(`${c.id}:skip`, () => ok(client.DELETE("/api/contact-emails/{email_id}/skip-verification", { params: { path: { email_id: email.id } } })), { done: "The address will be checked again." }) }]
        : PROVEN.has(email.status)
          ? []
          : [{ label: "Skip the address check", onSelect: () => setPanel("skip") }]
      : []),
    "divider",
    // Both roles that may change a record hold suppressions.write (outbound/domain/permissions.py).
    ...(optedOut
      ? []
      : [
          {
            label: "Do not contact",
            danger: true,
            onSelect: () =>
              ask({
                key: `${c.id}:suppress`,
                danger: true,
                title: `Never contact ${name} again?`,
                body: `Their address goes on the do-not-contact list, unsent ${words.messages.toLowerCase()} to them are cancelled, and any draft waiting in your mailbox is deleted. This is permanent: it cannot be undone.`,
                label: "Do not contact",
                done: `${name} is on the do-not-contact list.`,
                run: () => ok(client.POST("/api/contacts/{contact_id}/suppress", cid)),
                after: (result) => onSuppressed({ name, ...privacyResult(result as Schemas["PrivacyOut"]) }),
              }),
          },
        ]),
    {
      label: "Remove person",
      danger: true,
      onSelect: () =>
        ask({ key: `${c.id}:remove`, danger: true, title: `Remove ${name} from this ${record}?`, body: "Use this for someone who does not belong here, such as a wrong match from a search. Their card, addresses and consents are deleted; nothing goes on the do-not-contact list. This cannot be undone.", label: "Remove person", done: `${name} removed.`, run: () => ok(client.DELETE("/api/contacts/{contact_id}", cid)) }),
    },
  ];
  return (
    <li ref={row} id={personHash(c.id)} className={`scroll-mt-24 py-4 first:pt-0 ${linkedTo ? "-mx-2 rounded-lg bg-primary-soft px-2" : ""}`}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-2 text-body font-semibold text-ink">
            <span className="tnum inline-flex size-6 shrink-0 items-center justify-center rounded-full bg-surface-2 text-label text-ink-2" title="Rank: the first usable person is written to" aria-label={`Rank ${c.rank}`}>
              {c.rank}
            </span>
            {name}
          </div>
          <div className="text-small text-ink-2">
            {c.title ?? "Role not known"}
            {c.created_at && <span className="text-muted"> · found {ago(c.created_at)}</span>}
          </div>
          <ul className="mt-1.5 space-y-1">
            {addresses.map((e) => (
              <li key={e.id} className="flex flex-wrap items-center gap-1.5">
                <span className="min-w-0 text-small break-all text-ink">{e.email ?? "(erased)"}</span>
                {e.email && <AddressPill email={e} />}
                {(e.found_by || e.verified_by) && (
                  <span className="text-small text-muted">
                    {e.found_by && `found by ${serviceName(e.found_by)}`}
                    {e.found_by && e.verified_by && " · "}
                    {e.verified_by && `checked by ${serviceName(e.verified_by)}${e.verified_at ? ` ${ago(e.verified_at)}` : ""}`}
                  </span>
                )}
              </li>
            ))}
          </ul>
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
            {addresses.length === 0 && <StatusBadge kind="unknown" label="No address" />}
            {c.refresh_email && <StatusBadge kind="working" label="Search queued: runs within 15 minutes" />}
            {writtenTo && <StatusBadge kind="working" label={`The ${words.message.toLowerCase()} is to this person`} />}
            {unconfirmed && <StatusBadge kind="check" label="Not confirmed" />}
            {away && <StatusBadge kind="unknown" label="Works elsewhere" />}
            {optedOut && <StatusBadge kind="fail" label="Do not contact" />}
            {forgotten && <StatusBadge kind="unknown" label="Erased" />}
            {c.linkedin_url && (
              <a href={c.linkedin_url} target="_blank" rel="noreferrer" className="inline-flex min-h-6 items-center gap-1 text-label font-semibold text-primary hover:underline">
                LinkedIn <ExternalLink className="size-3" aria-hidden />
              </a>
            )}
          </div>
          {(unconfirmed || away) && c.placement_note && <p className="mt-1 text-small text-muted">{c.placement_note}</p>}
          {!forgotten && <PersonLinks companyId={company.id} contactId={c.id} here="record" className="mt-1" />}
        </div>
        {!readOnly && !forgotten && <MoreMenu label={`More for ${name}`} items={items} busy={act.busy?.startsWith(c.id) ?? false} />}
      </div>
      {!readOnly && (unconfirmed || away || workable) && (
        <div className="mt-2 flex flex-wrap gap-x-1 gap-y-1">
          {(unconfirmed || away) && (
            <Button size="sm" variant="secondary" busy={act.is(`${c.id}:confirm`)} onClick={() => void act.run(`${c.id}:confirm`, () => ok(client.POST("/api/contacts/{contact_id}/confirm", cid)), { done: `${name} confirmed.` })}>
              {away ? "They do work here" : "Confirm they work here"}
            </Button>
          )}
          {workable && !(email?.email && (PROVEN.has(email.status) || email.verification_skipped)) && (
            <Button size="sm" variant="tertiary" busy={act.is(`${c.id}:retry`)} onClick={() => void act.run(`${c.id}:retry`, () => ok(client.POST("/api/contacts/{contact_id}/retry-email", cid)), { done: "Looking for the address again." })}>
              {kind === "job_seeker" ? "Find address again" : "Find email again"}
            </Button>
          )}
          {workable && c.linkedin_url && (
            <Button size="sm" variant="tertiary" busy={act.is(`${c.id}:write`)} onClick={() => void act.run(`${c.id}:write`, () => ok(client.POST("/api/contacts/{contact_id}/linkedin", cid)), { done: "LinkedIn message written. Find it in LinkedIn messages." })}>
              Write LinkedIn message
            </Button>
          )}
        </div>
      )}
      {panel === "edit" && <EditPerson contact={c} company={company} onClose={() => setPanel(null)} />}
      {panel === "consent" && <ConsentForm contact={c} onClose={() => setPanel(null)} />}
      {panel === "skip" && email && <SkipForm email={email} name={name} onClose={() => setPanel(null)} />}
    </li>
  );
}

type MenuItem = { label: string; onSelect: () => void; danger?: boolean };

/** "⋯": a small menu of everything else that can be done to one person. Escape or a click outside closes it. */
function MoreMenu({ label, items, busy }: { label: string; items: (MenuItem | "divider")[]; busy: boolean }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    const key = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", key);
    box.current?.querySelector<HTMLElement>("[role=menuitem]")?.focus();
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", key);
    };
  }, [open]);
  const move = (e: ReactKeyboardEvent) => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const all = [...(box.current?.querySelectorAll<HTMLElement>("[role=menuitem]") ?? [])];
    const at = all.indexOf(document.activeElement as HTMLElement);
    all[(at + (e.key === "ArrowDown" ? 1 : all.length - 1)) % all.length]?.focus();
  };
  return (
    <div ref={box} className="relative shrink-0">
      <Button variant="tertiary" size="sm" aria-label={label} aria-haspopup="menu" aria-expanded={open} busy={busy} onClick={() => setOpen(!open)}>
        {!busy && <MoreHorizontal className="size-5" aria-hidden />}
      </Button>
      {open && (
        <div role="menu" aria-label={label} onKeyDown={move} className="absolute top-full right-0 z-20 mt-1 w-60 rounded-xl border border-line bg-surface py-1 shadow-3">
          {items.map((item, i) =>
            item === "divider" ? (
              <div key={i} role="separator" className="my-1 border-t border-line" />
            ) : (
              <button
                key={item.label}
                type="button"
                role="menuitem"
                onClick={() => {
                  setOpen(false);
                  item.onSelect();
                }}
                className={`flex min-h-10 w-full items-center px-3 text-left text-body hover:bg-surface-2 focus-visible:bg-surface-2 focus-visible:outline-none ${item.danger ? "text-error" : "text-ink"}`}
              >
                {item.label}
              </button>
            ),
          )}
        </div>
      )}
    </div>
  );
}

function Panel({ children }: { children: ReactNode }) {
  return <div className="mt-3 space-y-3 rounded-lg border border-line bg-surface-2 p-3">{children}</div>;
}

/** Correct a person or give them a new address; "Save and try the email step again" also restarts that step. */
function EditPerson({ contact, company, onClose }: { contact: Contact; company: Company; onClose: () => void }) {
  const kind = useKind();
  const { run, is } = useAct();
  const [name, setName] = useState(contact.full_name ?? "");
  const [title, setTitle] = useState(contact.title ?? "");
  const [email, setEmail] = useState("");
  const [linkedin, setLinkedin] = useState(contact.linkedin_url ?? "");
  const current = primaryEmail(contact)?.email;
  const step = kind === "job_seeker" ? "address" : "email";
  const save = async (retry: boolean) => {
    const done = await run(retry ? "edit-retry" : "edit", async () => {
      await ok(
        client.PATCH("/api/contacts/{contact_id}", {
          params: { path: { contact_id: contact.id } },
          body: {
            full_name: name.trim(),
            title: title.trim(),
            email: email.trim() || undefined,
            // Sent only when changed, so saving a name does not mark the profile as yours.
            linkedin_url: linkedin.trim() !== (contact.linkedin_url ?? "") ? linkedin.trim() : undefined,
          },
        }),
      );
      if (retry) await ok(client.POST("/api/companies/{company_id}/retry", { params: { path: { company_id: company.id } } }));
    }, { done: retry ? `Saved. The ${step} step runs again.` : "Saved." });
    if (done) onClose();
  };
  return (
    <Panel>
      <Field label="Name">{(p) => <Input {...p} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
      <Field label="Job title">{(p) => <Input {...p} value={title} onChange={(e) => setTitle(e.target.value)} />}</Field>
      <Field label={current ? "New work email" : "Work email"} hint={current ? `Replaces ${current} as the one written to; the old one is kept as history.` : "Optional; blank means it is looked up."}>
        {(p) => <Input {...p} type="email" value={email} onChange={(e) => setEmail(e.target.value)} />}
      </Field>
      <Field label="LinkedIn profile" hint="Empty removes it. Yours is kept: research won't replace it.">
        {(p) => <Input {...p} value={linkedin} placeholder="https://www.linkedin.com/in/…" onChange={(e) => setLinkedin(e.target.value)} />}
      </Field>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="secondary" busy={is("edit")} disabled={!name.trim() || is("edit-retry")} onClick={() => void save(false)}>
          Save
        </Button>
        <Button size="sm" variant="secondary" busy={is("edit-retry")} disabled={!name.trim() || is("edit")} onClick={() => void save(true)}>
          Save and try the {step} step again
        </Button>
        <Button size="sm" variant="tertiary" onClick={onClose}>
          Cancel
        </Button>
      </div>
    </Panel>
  );
}

function ConsentForm({ contact, onClose }: { contact: Contact; onClose: () => void }) {
  const { run, is } = useAct();
  const [basis, setBasis] = useState<Schemas["ConsentBasis"]>("express");
  const [evidence, setEvidence] = useState("");
  const save = async () => {
    const done = await run("consent", () => ok(client.POST("/api/contacts/{contact_id}/consents", { params: { path: { contact_id: contact.id } }, body: { basis, evidence: evidence.trim() } })), { done: "Consent recorded." });
    if (done) onClose();
  };
  return (
    <Panel>
      <Field label="Why you may contact them">
        {(p) => (
          <Select {...p} value={basis} onChange={(e) => setBasis(e.target.value as Schemas["ConsentBasis"])}>
            {BASES.map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <Field label="Where that came from" hint="Kept with the record.">
        {(p) => <Textarea {...p} rows={2} value={evidence} onChange={(e) => setEvidence(e.target.value)} placeholder="e.g. they replied on 3 Dec" />}
      </Field>
      <div className="flex gap-2">
        <Button size="sm" variant="secondary" busy={is("consent")} disabled={!evidence.trim()} onClick={() => void save()}>
          Save consent
        </Button>
        <Button size="sm" variant="tertiary" onClick={onClose}>
          Cancel
        </Button>
      </div>
    </Panel>
  );
}

/** Write to an address whatever the check said; the reason is kept, and approving asks again. Undo checks it again. */
function SkipForm({ email, name, onClose }: { email: Email; name: string; onClose: () => void }) {
  const { words } = useMode();
  const { run, is } = useAct();
  const [reason, setReason] = useState("");
  const path = { params: { path: { email_id: email.id } } };
  const save = async () => {
    const done = await run("skip", () => ok(client.POST("/api/contact-emails/{email_id}/skip-verification", { ...path, body: { reason: reason.trim() } })), {
      done: "The check is skipped for this address.",
      undo: () => ok(client.DELETE("/api/contact-emails/{email_id}/skip-verification", path)),
    });
    if (done) onClose();
  };
  return (
    <Panel>
      <p className="text-small text-ink-2">
        Write to {email.email} without proof? If you know it works for {name}, no more checks are paid for, it becomes the address written to, and approving the {words.message.toLowerCase()} asks you to confirm. {email.status === "invalid" && "The check called it invalid, so it will probably bounce. "}The do-not-contact list still applies.
      </p>
      <Field label="Why" hint="Kept with the record, with your name.">
        {(p) => <Textarea {...p} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="For example: I have written to them at this address before" />}
      </Field>
      <div className="flex gap-2">
        <Button size="sm" variant="secondary" busy={is("skip")} disabled={!reason.trim()} onClick={() => void save()}>
          Skip the check
        </Button>
        <Button size="sm" variant="tertiary" onClick={onClose}>
          Cancel
        </Button>
      </div>
    </Panel>
  );
}

const SELLER_ROLES = ["Founder", "Co-founder", "CEO", "CTO", "Head of Engineering", "Recruiter", "Head of Talent", "Head of Sales"];
type Found = Schemas["PeopleFoundOut"];

/** What happened for one person found, in a few plain words. */
function foundLines(p: Schemas["ReachedPersonOut"], seeker: boolean): string[] {
  const address = seeker ? "work address" : "email";
  if (!p.confirmed) return p.email || p.linkedin ? ["confirm they work here first"] : ["not placed at the company yet: confirm them above"];
  const lines: string[] = [];
  if (p.email) lines.push(p.email === "asked" ? `looking for their ${address}` : `${address}: ${p.email}`);
  if (p.linkedin) lines.push(p.linkedin === "written" ? "LinkedIn message written" : `LinkedIn: ${p.linkedin}`);
  return lines;
}

function FindMore({ company }: { company: Company }) {
  const kind = useKind();
  const seeker = kind === "job_seeker";
  const trackWords = useTrack().words;
  const record = useMode().words.record.toLowerCase();
  const { run, is } = useAct();
  const [open, setOpen] = useState(false);
  const [roles, setRoles] = useState<string[]>([]);
  const [own, setOwn] = useState("");
  const [reach, setReach] = useState<Reach>("none");
  const [result, setResult] = useState<Found | null>(null);
  const presets = seeker ? trackWords.recordRoles : SELLER_ROLES;
  const chips = [...presets, ...roles.filter((r) => !presets.includes(r))];
  const toggle = (r: string) => setRoles((a) => (a.includes(r) ? a.filter((x) => x !== r) : a.length < 4 ? [...a, r] : a));
  const addOwn = () => {
    const r = own.trim();
    if (!r || roles.length >= 4) return;
    if (!roles.some((x) => x.toLowerCase() === r.toLowerCase())) setRoles([...roles, r]);
    setOwn("");
  };
  const find = () => {
    setResult(null);
    void run("find-people", () => ok(client.POST("/api/companies/{company_id}/find-people", { params: { path: { company_id: company.id } }, body: { roles, reach } })), {
      after: (r) => setResult(r as Found),
      done: "Search finished.",
      fail: "The search didn't finish. Nothing was changed.",
    });
  };
  return (
    <div>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex min-h-10 w-full items-center justify-center text-body font-semibold text-primary hover:underline">
        Find more people by role
      </button>
      {open && (
        <div className="space-y-3 rounded-lg border border-line p-3">
          <div className="flex flex-wrap gap-2" role="group" aria-label="Roles">
            {chips.map((r) => (
              <ChipToggle key={r} picked={roles.includes(r)} onToggle={() => toggle(r)}>
                {r}
              </ChipToggle>
            ))}
          </div>
          <div className="flex gap-2">
            <Input
              aria-label="Another role"
              value={own}
              onChange={(e) => setOwn(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  addOwn();
                }
              }}
              placeholder="Another role, e.g. Head of Operations"
              className="min-w-0 flex-1"
            />
            <Button size="sm" onClick={addOwn} disabled={!own.trim() || roles.length >= 4}>
              Add
            </Button>
          </div>
          <p className="text-small text-muted">Up to 4. Leave empty to use your usual titles. A search uses a few AI credits.</p>
          <Segmented
            label="What to do with who is found"
            value={reach}
            onChange={setReach}
            options={[
              { value: "none", label: "Just add them" },
              { value: "email", label: seeker ? "Find address" : "Find email" },
              { value: "linkedin", label: "LinkedIn message" },
              { value: "both", label: "Both" },
            ]}
          />
          <Button variant="secondary" size="sm" busy={is("find-people")} onClick={find}>
            Search
          </Button>
          {result && (
            <div role="status" className="space-y-2 border-t border-line pt-3">
              <p className="text-body text-ink">
                Found {result.found}, added {result.added}
                {result.added ? `: ${result.works_here} work here, ${result.unsure} to confirm.` : "."}
                {result.retried ? ` The ${record} goes on at the next run.` : ""}
                {result.queued_run_id ? ` A run is looking for their ${seeker ? "work addresses" : "email addresses"}.` : ""}
              </p>
              {(result.people ?? []).length === 0 ? (
                <p className="text-small text-muted">Nobody new.</p>
              ) : (
                <ul className="divide-y divide-line">
                  {(result.people ?? []).map((p) => (
                    <li key={p.contact_id} className="py-2">
                      <div className="flex flex-wrap items-center gap-2 text-body">
                        <span className="font-semibold text-ink">{p.name}</span>
                        {p.title && <span className="text-muted">{p.title}</span>}
                        {!p.confirmed && <StatusBadge kind="check" label="To confirm" />}
                      </div>
                      {foundLines(p, seeker).map((line) => (
                        <p key={line} className="text-small text-muted">
                          {line}
                        </p>
                      ))}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function AddPerson({ company }: { company: Company }) {
  const toast = useToast();
  const { run } = useAct();
  const [name, setName] = useState("");
  const [title, setTitle] = useState("");
  const [email, setEmail] = useState("");
  const [basis, setBasis] = useState<Schemas["ConsentBasis"] | "">("");
  const [evidence, setEvidence] = useState("");
  const consented = Boolean(basis && evidence.trim());
  // A consent answers only these two holds (outbound/domain/policies.py); every other hold stays.
  const consentHold = company.status === "held" && (company.hold_reason === "consent_required" || company.hold_reason === "entity_unknown");
  const releases = consented && consentHold;
  const record = useMode().words.record.toLowerCase();
  const [stillHeld, setStillHeld] = useState(false);
  const add = useMutation({
    mutationFn: () => {
      let refused = false;
      setStillHeld(false);
      return run("add-person", async () => {
        await ok(client.POST("/api/companies/{company_id}/people", { params: { path: { company_id: company.id } }, body: { full_name: name.trim(), title: title.trim() || null, email: email.trim() || null, consent_basis: consented ? (basis as Schemas["ConsentBasis"]) : null, consent_evidence: consented ? evidence.trim() : null } }));
        // The person is saved by now, so a refused release is not a failed add.
        if (releases)
          await ok(client.POST("/api/companies/{company_id}/release-hold", { params: { path: { company_id: company.id } }, body: {} })).catch(() => {
            refused = true;
            setStillHeld(true);
          });
      }, { done: () => (refused ? `Person added. This ${record} stays on hold.` : releases ? "Person added and the hold released." : "Person added."), fail: "We couldn't add them. Check the details and try again." });
    },
    onSuccess: (done) => {
      if (!done) return;
      setName("");
      setTitle("");
      setEmail("");
      setBasis("");
      setEvidence("");
    },
    onError: (e) => toast({ tone: "error", message: problemText(e) }),
  });
  return (
    <details id="add-person" className="rounded-lg border border-line" open={consentHold ? true : undefined}>
      <summary className="min-h-10 cursor-pointer px-3 py-2 text-body font-semibold text-ink hover:bg-surface-2">Add someone you know</summary>
      <div className="grid gap-3 border-t border-line p-3">
        <Field label="Full name" hint={name.trim() && !/\s/.test(name.trim()) && !email.trim() ? "First and last name, or give their work email, so the address can be found." : undefined}>
          {(p) => <Input {...p} value={name} onChange={(e) => setName(e.target.value)} placeholder="First and last name" />}
        </Field>
        <Field label="Role">{(p) => <Input {...p} value={title} onChange={(e) => setTitle(e.target.value)} />}</Field>
        <Field label="Email (optional)">{(p) => <Input {...p} type="email" value={email} onChange={(e) => setEmail(e.target.value)} />}</Field>
        <Field label="Why you may contact them" hint="Needed for some countries; also releases a consent hold.">
          {(p) => (
            <Select {...p} value={basis} onChange={(e) => setBasis(e.target.value as Schemas["ConsentBasis"] | "")}>
              <option value="">Not recorded</option>
              {BASES.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </Select>
          )}
        </Field>
        {basis && <Field label="Where that came from">{(p) => <Input {...p} value={evidence} onChange={(e) => setEvidence(e.target.value)} placeholder="e.g. they replied on 3 Dec" />}</Field>}
        {releases && <p className="text-small text-ink-2">Adding them also releases the hold, and work on this {record} goes on.</p>}
        {stillHeld && (
          <p role="status" className="text-small text-attention">
            The person is saved. The hold was not released: this {record} stays on hold.
          </p>
        )}
        <div>
          <Button variant="secondary" size="sm" busy={add.isPending} disabled={!name.trim() || (Boolean(basis) && !evidence.trim())} disabledReason="Add a name and the evidence first." onClick={() => add.mutate()}>
            {releases ? "Add and release hold" : "Add person"}
          </Button>
        </div>
      </div>
    </details>
  );
}
