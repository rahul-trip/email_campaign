import { useMutation } from "@tanstack/react-query";
import { A } from "../../mode/dictionary";
import { ExternalLink, MoreHorizontal } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent, type ReactNode } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { emailKind } from "../../lib/cards";
import { useKind } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { StatusBadge } from "../../ui/badges";
import { Button, Empty } from "../../ui/core";
import { ChipToggle, Field, Input, Segmented, Select, Textarea } from "../../ui/form";
import { ConfirmDialog, useToast } from "../../ui/overlay";
import { problemText, useAct } from "./act";
import type { Company } from "./data";

type Contact = Schemas["ContactOut"];
type Email = Schemas["EmailOut"];
type Reach = NonNullable<Schemas["FindPeopleIn"]["reach"]>;
const WORKABLE = new Set(["candidate", "active"]);
const PROVEN = new Set(["valid", "catch_all_resolved"]);
const ROLES = ["Founder", "CEO", "CTO", "Head of Engineering", "Recruiter", "Head of Talent", "Head of Sales"];
const BASES: [Schemas["ConsentBasis"], string][] = [
  ["express", "They agreed to be contacted"],
  ["conspicuous_publication", "Address published openly"],
  ["voluntary_disclosure", "They gave you the address"],
  ["existing_relationship", "Existing business relationship"],
];

const primaryEmail = (c: Contact): Email | undefined => c.emails.find((x) => x.is_primary) ?? c.emails[0];

/** The address, as a status: Verified, Needs check, Invalid or No address. */
function AddressPill({ contact }: { contact: Contact }) {
  const e = primaryEmail(contact);
  if (!e?.email) return <StatusBadge kind="unknown" label="No address" />;
  if (e.verification_skipped) return <StatusBadge kind="check" label="Check skipped" />;
  const k = emailKind(e.status);
  return <StatusBadge kind={k} label={k === "verified" ? "Verified" : k === "fail" ? "Invalid" : "Needs check"} />;
}

type Confirming = { title: string; body: string; label: string; danger?: boolean; key: string; run: () => Promise<unknown>; done: string };

/**
 * Everyone found at this company, each with their address status and a More menu to correct them.
 * Below: check who still works here, find more by role, add someone you know.
 */
export function PeopleCard({ company, contacts, readOnly, liveRecipient }: { company: Company; contacts: Contact[]; readOnly: boolean; liveRecipient?: string | null }) {
  const { words } = useMode();
  const act = useAct();
  const [confirming, setConfirming] = useState<Confirming | null>(null);
  const here = contacts.filter((c) => c.status !== "not_here");
  const away = contacts.length - here.length;
  const record = words.record.toLowerCase();
  const confirm = async () => {
    if (!confirming) return;
    if (await act.run(confirming.key, confirming.run, { done: confirming.done })) setConfirming(null);
  };
  return (
    <div>
      {here.length === 0 ? (
        <Empty title="No people yet">Research looks for people on the company's site. Find more by role below, or add someone you know.</Empty>
      ) : (
        <ul className="divide-y divide-line">
          {here.map((c) => (
            <Person key={c.id} contact={c} company={company} readOnly={readOnly} act={act} ask={setConfirming} writtenTo={c.id === liveRecipient} />
          ))}
        </ul>
      )}
      {away > 0 && <p className="mt-3 text-small text-muted">{away} found who work elsewhere were set aside and are never written to.</p>}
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
                done: "Checked who works here.",
                run: () => ok(client.POST("/api/companies/{company_id}/check-people", { params: { path: { company_id: company.id } } })),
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

function Person({ contact: c, company, readOnly, act, ask, writtenTo }: { contact: Contact; company: Company; readOnly: boolean; act: Act; ask: (c: Confirming) => void; writtenTo: boolean }) {
  const { words } = useMode();
  const kind = useKind();
  const [panel, setPanel] = useState<null | "edit" | "consent" | "skip">(null);
  const name = c.full_name ?? words.contact;
  const email = primaryEmail(c);
  const cid = { params: { path: { contact_id: c.id } } };
  const record = words.record.toLowerCase();
  const workable = WORKABLE.has(c.status);
  const items: (MenuItem | "divider")[] = [
    { label: "Edit person", onSelect: () => setPanel("edit") },
    {
      label: "Doesn't work here",
      onSelect: () =>
        ask({ key: `${c.id}:not-here`, title: `${name} doesn't work here?`, body: `They are set aside and never written to from this ${record}. Anything unsent to them is cancelled, and the next person in line is used.`, label: "They don't work here", done: `${name} set aside.`, run: () => ok(client.POST("/api/contacts/{contact_id}/not-here", { ...cid, body: { note: "" } })) }),
    },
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
      : { label: "Find LinkedIn", onSelect: () => void act.run(`${c.id}:li`, () => ok(client.POST("/api/contacts/{contact_id}/find-linkedin", cid)), { done: "LinkedIn search finished." }) },
    { label: "Record consent", onSelect: () => setPanel("consent") },
    ...(email?.email
      ? email.verification_skipped
        ? [{ label: "Check it again", onSelect: () => void act.run(`${c.id}:skip`, () => ok(client.DELETE("/api/contact-emails/{email_id}/skip-verification", { params: { path: { email_id: email.id } } })), { done: "The address will be checked again." }) }]
        : PROVEN.has(email.status)
          ? []
          : [{ label: "Skip the address check", onSelect: () => setPanel("skip") }]
      : []),
    "divider",
    {
      label: "Remove person",
      danger: true,
      onSelect: () =>
        ask({ key: `${c.id}:remove`, danger: true, title: `Remove ${name} from this ${record}?`, body: "Use this for someone who does not belong here, such as a wrong match from a search. Their card, addresses and consents are deleted; nothing goes on the do-not-contact list. This cannot be undone.", label: "Remove person", done: `${name} removed.`, run: () => ok(client.DELETE("/api/contacts/{contact_id}", cid)) }),
    },
  ];
  return (
    <li className="py-4 first:pt-0">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="text-body font-semibold text-ink">{name}</div>
          <div className="text-small text-ink-2">{c.title ?? "Role not known"}</div>
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
            <AddressPill contact={c} />
            {c.status === "unconfirmed" && <StatusBadge kind="check" label="Not confirmed" />}
            {c.linkedin_url && (
              <a href={c.linkedin_url} target="_blank" rel="noreferrer" className="inline-flex min-h-6 items-center gap-1 text-label font-semibold text-primary hover:underline">
                LinkedIn <ExternalLink className="size-3" aria-hidden />
              </a>
            )}
          </div>
        </div>
        {!readOnly && <MoreMenu label={`More for ${name}`} items={items} busy={act.busy?.startsWith(c.id) ?? false} />}
      </div>
      {!readOnly && (c.status === "unconfirmed" || workable) && (
        <div className="mt-2 flex flex-wrap gap-x-1 gap-y-1">
          {c.status === "unconfirmed" && (
            <Button size="sm" variant="secondary" busy={act.is(`${c.id}:confirm`)} onClick={() => void act.run(`${c.id}:confirm`, () => ok(client.POST("/api/contacts/{contact_id}/confirm", cid)), { done: `${name} confirmed.` })}>
              Confirm they work here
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

function FindMore({ company }: { company: Company }) {
  const kind = useKind();
  const { run, is } = useAct();
  const [open, setOpen] = useState(false);
  const [roles, setRoles] = useState<string[]>([]);
  const [reach, setReach] = useState<Reach>("none");
  const find = () =>
    void run("find-people", () => ok(client.POST("/api/companies/{company_id}/find-people", { params: { path: { company_id: company.id } }, body: { roles, reach } })), {
      done: "Search finished.",
      fail: "The search didn't finish. Nothing was changed.",
    });
  return (
    <div>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex min-h-10 w-full items-center justify-center text-body font-semibold text-primary hover:underline">
        Find more people by role
      </button>
      {open && (
        <div className="space-y-3 rounded-lg border border-line p-3">
          <div className="flex flex-wrap gap-2" role="group" aria-label="Roles">
            {ROLES.map((r) => (
              <ChipToggle key={r} picked={roles.includes(r)} onToggle={() => setRoles((a) => (a.includes(r) ? a.filter((x) => x !== r) : a.length < 4 ? [...a, r] : a))}>
                {r}
              </ChipToggle>
            ))}
          </div>
          <p className="text-small text-muted">Up to 4. Leave empty to use your usual titles. A search uses a few AI credits.</p>
          <Segmented
            label="What to do with who is found"
            value={reach}
            onChange={setReach}
            options={[
              { value: "none", label: "Just add them" },
              { value: "email", label: kind === "job_seeker" ? "Find address" : "Find email" },
              { value: "linkedin", label: "LinkedIn message" },
              { value: "both", label: "Both" },
            ]}
          />
          <Button variant="secondary" size="sm" busy={is("find-people")} onClick={find}>
            Search
          </Button>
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
        <Field label="Full name">{(p) => <Input {...p} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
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
          <Button variant="secondary" size="sm" busy={add.isPending} disabled={!name.trim() || (Boolean(basis) && !evidence.trim())} onClick={() => add.mutate()}>
            {releases ? "Add and release hold" : "Add person"}
          </Button>
        </div>
      </div>
    </details>
  );
}
