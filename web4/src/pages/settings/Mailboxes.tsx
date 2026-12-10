/** Settings → Mailboxes: where approved messages are saved as drafts, and whether the domain is safe to send from. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Plus, RefreshCw } from "lucide-react";
import { useState } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { useCurrent } from "../../app/session";
import { ago } from "../../lib/format";
import { useSay } from "../../lib/words";
import { StatusBadge, type StatusKind } from "../../ui/badges";
import { Block, Button, Card, Empty, ErrorState } from "../../ui/core";
import { Field, Input, Select, Textarea } from "../../ui/form";
import { Notice } from "../../ui/Notice";
import { ConfirmDialog, useToast } from "../../ui/overlay";
import { Details, Panel, Problem, useViewing } from "./parts";

type Box = Schemas["MailboxOut"];
type Gateway = "gmail" | "graph";

const GATEWAY: Record<string, string> = { imap: "IMAP", gmail: "Google", graph: "Microsoft 365", emailengine: "EmailEngine", smartlead: "Smartlead", instantly: "Instantly" };
const STATUS: Record<Box["status"], { kind: StatusKind; label: string }> = {
  active: { kind: "pass", label: "Connected" },
  paused: { kind: "unknown", label: "Paused" },
  error: { kind: "fail", label: "Problem" },
  needs_reconnect: { kind: "fail", label: "Needs reconnecting" },
};

const FREE_MAIL = new Set(["gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com", "icloud.com", "me.com", "proton.me", "protonmail.com", "aol.com"]);

const CHECKS = [
  ["mx", "MX", "Where mail for the domain is delivered"],
  ["spf", "SPF", "Which servers may send for the domain"],
  ["dkim", "DKIM", "A signature that proves the mail was not altered"],
  ["dmarc", "DMARC", "What receivers do with mail that fails the other checks"],
] as const;
type DnsRecord = { ok: boolean; detail: string };
const recordsOf = (box: Box): { key: string; name: string; why: string; rec: DnsRecord }[] | null => {
  const report = box.dns_check as { [key: string]: DnsRecord | undefined } | null;
  if (!report) return null;
  return CHECKS.flatMap(([key, name, why]) => (report[key] ? [{ key, name, why, rec: report[key] as DnsRecord }] : []));
};

export function MailboxesTab() {
  const { me, workspace } = useCurrent();
  const admin = workspace.role === "admin";
  const viewing = useViewing();
  const say = useSay();
  const toast = useToast();
  const queryClient = useQueryClient();
  const boxes = useQuery({ queryKey: ["mailboxes"], queryFn: () => ok(client.GET("/api/mailboxes")) });
  const options = useQuery({ queryKey: ["mailbox-options"], queryFn: () => ok(client.GET("/api/mailboxes/options")) });
  const [imap, setImap] = useState<{ address: string } | null>(null);
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["mailboxes"] });
  const gateways = options.data?.gateways ?? ["imap"];
  const oauth = useMutation({
    mutationFn: (gateway: Gateway) => ok(client.POST("/api/mailboxes/oauth/start", { body: { gateway } })),
    onSuccess: ({ url }) => window.location.assign(url),
    onError: (e) => toast({ tone: "error", message: e instanceof Error ? e.message : "Could not start the sign-in." }),
  });
  const reconnect = (box: Box) => (box.gateway === "gmail" || box.gateway === "graph" ? oauth.mutate(box.gateway) : setImap({ address: box.address }));
  const list = boxes.data ?? [];
  const broken = list.filter((b) => b.status === "needs_reconnect");
  const none = boxes.data && list.length === 0;

  return (
    <>
      {broken.length > 0 && (
        <Notice tone="warn" title={`${broken.length === 1 ? "One mailbox needs" : `${broken.length} mailboxes need`} reconnecting`}>
          Drafts for {broken.length === 1 ? "it are" : "them are"} paused. Nothing is lost.
        </Notice>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-title font-semibold text-ink">Mailboxes</h2>
          <p className="mt-1 text-small text-muted">{say("Approved emails are saved as drafts in a mailbox you connect here. You press Send in your own mail program; nothing is sent without you.", "Approved notes are saved as drafts in a mailbox you connect here. You press Send in your own mail program; nothing is sent without you.")}</p>
        </div>
        {!viewing && <ConnectMenu gateways={gateways} first={Boolean(none) && broken.length === 0} busy={oauth.isPending} onOauth={(g) => oauth.mutate(g)} onImap={() => setImap({ address: "" })} />}
      </div>
      {options.data && !viewing && !gateways.some((g) => g !== "imap") && <p className="text-small text-muted">Microsoft and Google sign-in is coming; connect with an app password for now.</p>}
      {imap && <ImapForm start={imap.address} onClose={() => setImap(null)} onDone={() => { setImap(null); refresh(); toast({ message: "Mailbox connected." }); }} />}
      {boxes.isError ? (
        <ErrorState onRetry={() => void boxes.refetch()} />
      ) : !boxes.data ? (
        <>
          <Block className="h-32" />
          <Block className="h-32" />
        </>
      ) : none ? (
        <Empty title="No mailbox connected">Connect one and approved {say("emails", "notes")} are saved there as drafts. Until then they wait.</Empty>
      ) : (
        list.map((box) => (
          <MailboxCard key={box.id} box={box} may={!viewing && (admin || (box.owner_user_id === me.user.id && box.owner_user_id !== null))} admin={admin && !viewing} onChange={refresh} onReconnect={() => reconnect(box)} reconnecting={oauth.isPending} />
        ))
      )}
      {list.length > 0 && <DomainSafety boxes={list} may={!viewing} onChange={refresh} />}
    </>
  );
}

function ConnectMenu({ gateways, first, busy, onOauth, onImap }: { gateways: string[]; first: boolean; busy: boolean; onOauth: (g: Gateway) => void; onImap: () => void }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex flex-col items-end gap-2">
      <Button variant={first ? "primary" : "secondary"} aria-expanded={open} onClick={() => setOpen((v) => !v)}>
        <Plus className="size-4" aria-hidden /> Connect a mailbox
      </Button>
      {open && (
        <div className="flex flex-wrap justify-end gap-2">
          {gateways.includes("graph") && (
            <Button variant="secondary" size="sm" busy={busy} onClick={() => onOauth("graph")}>
              Microsoft 365
            </Button>
          )}
          {gateways.includes("gmail") && (
            <Button variant="secondary" size="sm" busy={busy} onClick={() => onOauth("gmail")}>
              Google
            </Button>
          )}
          <Button variant="secondary" size="sm" onClick={() => { setOpen(false); onImap(); }}>
            Other (IMAP)
          </Button>
        </div>
      )}
    </div>
  );
}

function MailboxCard({ box, may, admin, onChange, onReconnect, reconnecting }: { box: Box; may: boolean; admin: boolean; onChange: () => void; onReconnect: () => void; reconnecting: boolean }) {
  const toast = useToast();
  const [removing, setRemoving] = useState(false);
  const path = { params: { path: { mailbox_id: box.id } } };
  const status = STATUS[box.status];
  const fail = (e: unknown) => toast({ tone: "error", message: e instanceof Error ? e.message : "That did not work. Try again." });
  const test = useMutation({
    mutationFn: () => ok(client.POST("/api/mailboxes/{mailbox_id}/test", path)),
    onSuccess: (r) => {
      toast({ tone: r.ok ? "good" : "error", message: r.detail || (r.ok ? "The mailbox works." : "The mailbox did not answer.") });
      onChange();
    },
    onError: fail,
  });
  const pause = useMutation({ mutationFn: () => ok(client.POST("/api/mailboxes/{mailbox_id}/pause", path)), onSuccess: onChange, onError: fail });
  const resume = useMutation({ mutationFn: () => ok(client.POST("/api/mailboxes/{mailbox_id}/resume", path)), onSuccess: onChange, onError: fail });
  const makeDefault = useMutation({ mutationFn: () => ok(client.POST("/api/mailboxes/{mailbox_id}/default", path)), onSuccess: onChange, onError: fail });
  const remove = useMutation({
    mutationFn: () => client.DELETE("/api/mailboxes/{mailbox_id}", path).then((r) => (r.response.ok ? true : Promise.reject(new Error("Could not remove the mailbox.")))),
    onSuccess: () => {
      setRemoving(false);
      onChange();
      toast({ message: `${box.address} removed.` });
    },
  });
  return (
    <Card as="section" className="space-y-3 p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-heading font-semibold break-all text-ink">{box.address} · {GATEWAY[box.gateway] ?? box.gateway}</span>
            {box.is_default && <span className="rounded-full border border-line-strong px-2 text-label font-semibold text-ink-2">Default</span>}
          </div>
          <p className="mt-1 text-small text-muted">
            Daily cap {box.daily_cap}
            {box.last_checked_at && <> · checked {ago(box.last_checked_at)}</>}
          </p>
        </div>
        <StatusBadge kind={status.kind} label={status.label} />
      </div>
      <Signer box={box} may={may} />
      {may && (
        <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3">
          {box.status === "needs_reconnect" && (
            <Button variant="primary" busy={reconnecting} onClick={onReconnect}>
              Reconnect
            </Button>
          )}
          <Button variant="secondary" size="sm" busy={test.isPending} onClick={() => test.mutate()}>
            <RefreshCw className="size-3.5" aria-hidden /> Test
          </Button>
          {box.status === "paused" ? (
            <Button variant="tertiary" size="sm" busy={resume.isPending} onClick={() => resume.mutate()}>
              Resume
            </Button>
          ) : box.status !== "needs_reconnect" ? (
            <Button variant="tertiary" size="sm" busy={pause.isPending} onClick={() => pause.mutate()}>
              Pause
            </Button>
          ) : null}
          {admin && !box.is_default && (
            <Button variant="tertiary" size="sm" busy={makeDefault.isPending} onClick={() => makeDefault.mutate()}>
              Make default
            </Button>
          )}
          <Button variant="tertiary" size="sm" className="ml-auto text-error hover:text-error" onClick={() => setRemoving(true)}>
            Remove mailbox
          </Button>
        </div>
      )}
      <ConfirmDialog
        open={removing}
        danger
        title={`Remove ${box.address}?`}
        confirmLabel="Remove mailbox"
        busy={remove.isPending}
        onCancel={() => setRemoving(false)}
        onConfirm={() => remove.mutate()}
      >
        Its stored password or sign-in is deleted{box.gateway === "gmail" ? " and Google is told to withdraw access" : ""}. Drafts already saved stay in the mailbox.
        <Problem error={remove.error} className="mt-3" />
      </ConfirmDialog>
    </Card>
  );
}

type Greeting = "" | "Hi" | "Hello" | "Dear";
type Signature = { signature_name: string; signature_title: string; greeting: Greeting; style_examples: string[] };
const GREETINGS: Greeting[] = ["Hi", "Hello", "Dear"];
const signatureOf = (box: Box): Signature => {
  const raw = (box.sender ?? {}) as { [key: string]: unknown };
  const greeting = String(raw.greeting ?? "");
  return {
    signature_name: String(raw.signature_name ?? ""),
    signature_title: String(raw.signature_title ?? ""),
    greeting: (GREETINGS as string[]).includes(greeting) ? (greeting as Greeting) : "",
    style_examples: Array.isArray(raw.style_examples) ? raw.style_examples.map(String).filter(Boolean).slice(0, 4) : [],
  };
};
const hasOwn = (sig: Signature) => Boolean(sig.signature_name || sig.signature_title || sig.greeting || sig.style_examples.length);
const EMPTY: Signature = { signature_name: "", signature_title: "", greeting: "", style_examples: [] };

/**
 * Who signs from this mailbox: its own signer when one is set, else the Sender profile's signature.
 * The owner of the mailbox (or an admin) sets one or clears it back to the profile's.
 */
function Signer({ box, may }: { box: Box; may: boolean }) {
  const say = useSay();
  const toast = useToast();
  const queryClient = useQueryClient();
  const own = signatureOf(box);
  const custom = hasOwn(own);
  const profile = useQuery({ queryKey: ["sender"], queryFn: () => ok(client.GET("/api/settings/sender-profile")), enabled: !custom });
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<Signature>(own);
  const [examples, setExamples] = useState<string[]>([0, 1, 2, 3].map((i) => own.style_examples[i] ?? ""));
  const path = { params: { path: { mailbox_id: box.id } } };
  const put = useMutation({
    mutationFn: (body: Signature) => ok(client.PUT("/api/mailboxes/{mailbox_id}/sender", { ...path, body })),
    onSuccess: (_, body) => {
      void queryClient.invalidateQueries({ queryKey: ["mailboxes"] });
      setEditing(false);
      toast({ message: hasOwn(body) ? `${box.address} now signs as ${body.signature_name || "set here"}.` : `${box.address} signs with the profile's signature again.` });
    },
  });
  const start = () => {
    setForm(own);
    setExamples([0, 1, 2, 3].map((i) => own.style_examples[i] ?? ""));
    put.reset();
    setEditing(true);
  };
  const body: Signature = { ...form, signature_name: form.signature_name.trim(), signature_title: form.signature_title.trim(), style_examples: examples.map((e) => e.trim()).filter(Boolean) };
  const changed = JSON.stringify(body) !== JSON.stringify(own);
  const p = (profile.data ?? {}) as { [key: string]: unknown };
  const profileName = [p.signature_name, p.signature_title].map((v) => String(v ?? "").trim()).filter(Boolean).join(", ");

  return (
    <div className="rounded-xl border border-line bg-surface-2 px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0 text-small">
          <span className="text-muted">Who signs: </span>
          {custom ? (
            <>
              <span className="font-semibold text-ink">{[own.signature_name, own.signature_title].filter(Boolean).join(", ") || "Set for this mailbox"}</span>
              <span className="text-muted"> · this mailbox only{own.greeting ? ` · opens with “${own.greeting}”` : ""}</span>
            </>
          ) : (
            <>
              <Link to="/settings" search={{ tab: "sender" }} className="font-semibold text-ink underline underline-offset-4 hover:text-primary">
                {profile.isPending ? "Sender profile" : profileName || "Not known"}
              </Link>
              <span className="text-muted"> · from the Sender profile</span>
            </>
          )}
        </div>
        {may && !editing && (
          <div className="flex flex-wrap gap-2">
            <Button variant="tertiary" size="sm" onClick={start}>
              {custom ? "Change signer" : "Set a signer for this mailbox"}
            </Button>
            {custom && (
              <Button variant="tertiary" size="sm" busy={put.isPending} onClick={() => put.mutate(EMPTY)}>
                Use the profile's signature
              </Button>
            )}
          </div>
        )}
      </div>
      {!editing && put.isError && <Problem error={put.error} className="mt-3" />}
      {editing && (
        <form
          className="mt-3 space-y-3 border-t border-line pt-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (changed) put.mutate(body);
          }}
        >
          <p className="text-small text-muted">{say("Emails drafted in this mailbox are signed like this. Anything left empty comes from the Sender profile.", "Notes drafted in this mailbox are signed like this. Anything left empty comes from your profile.")}</p>
          <fieldset disabled={put.isPending} className="min-w-0 space-y-3">
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label="Name">{(f) => <Input {...f} value={form.signature_name} maxLength={200} autoFocus onChange={(e) => setForm({ ...form, signature_name: e.target.value })} />}</Field>
              <Field label={say("Title", "Headline")}>{(f) => <Input {...f} value={form.signature_title} maxLength={200} onChange={(e) => setForm({ ...form, signature_title: e.target.value })} />}</Field>
              <Field label="Greeting">
                {(f) => (
                  <Select {...f} value={form.greeting} onChange={(e) => setForm({ ...form, greeting: e.target.value as Greeting })}>
                    <option value="">Same as the profile</option>
                    {GREETINGS.map((g) => (
                      <option key={g} value={g}>
                        {g} Jane,
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
            </div>
            <Details summary={`${say("Emails", "Notes")} this person has written (optional, up to four)`}>
              <p className="text-small text-muted">Read for tone, never copied.</p>
              <div className="grid gap-3 sm:grid-cols-2">
                {examples.map((example, i) => (
                  <Textarea key={i} rows={4} aria-label={`Past message ${i + 1}`} placeholder={`Past message ${i + 1}`} value={example} onChange={(e) => setExamples(examples.map((old, j) => (j === i ? e.target.value : old)))} />
                ))}
              </div>
            </Details>
          </fieldset>
          <Problem error={put.error} />
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="primary" size="sm" busy={put.isPending} disabled={!changed} disabledReason="Nothing has changed.">
              Save signer
            </Button>
            <Button variant="tertiary" size="sm" onClick={() => setEditing(false)} disabled={put.isPending}>
              Cancel
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}

/** One line per sending domain: how many checks pass, in plain words, with the records closed. */
function DomainSafety({ boxes, may, onChange }: { boxes: Box[]; may: boolean; onChange: () => void }) {
  const toast = useToast();
  const domains = [...new Set(boxes.map((b) => b.sending_domain))].filter((d) => !FREE_MAIL.has(d.toLowerCase()));
  const free = boxes.some((b) => FREE_MAIL.has(b.sending_domain.toLowerCase()));
  const check = useMutation({
    mutationFn: (id: string) => ok(client.POST("/api/settings/mailboxes/{mailbox_id}/dns-check", { params: { path: { mailbox_id: id } } })),
    onSuccess: onChange,
    onError: (e) => toast({ tone: "error", message: e instanceof Error ? e.message : "The check could not run." }),
  });
  if (domains.length === 0 && !free) return null;
  return (
    <Panel title="Domain safety" subtitle="Mail from a domain without these checks is more likely to land in spam.">
      <div className="space-y-4">
        {domains.map((domain) => {
          const box = boxes.find((b) => b.sending_domain === domain) as Box;
          const records = recordsOf(box);
          const passed = records?.filter((r) => r.rec.ok).length ?? 0;
          const failing = records?.filter((r) => !r.rec.ok) ?? [];
          return (
            <div key={domain} className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="text-body font-semibold text-ink">{domain}</span>{" "}
                  <span className="text-small text-muted">{records ? `${passed} of ${records.length} checks pass` : "Not checked yet"}</span>
                </div>
                <div className="flex items-center gap-2">
                  {records ? <StatusBadge kind={failing.length === 0 ? "pass" : "check"} label={failing.length === 0 ? "All pass" : "Needs check"} /> : null}
                  {may && (
                    <Button variant="secondary" size="sm" busy={check.isPending && check.variables === box.id} onClick={() => check.mutate(box.id)}>
                      <RefreshCw className="size-3.5" aria-hidden /> {records ? "Check again" : "Check now"}
                    </Button>
                  )}
                </div>
              </div>
              {failing.length > 0 && (
                <p className="text-small text-ink-2">
                  Not passing: {failing.map((f) => `${f.name} (${f.why.charAt(0).toLowerCase()}${f.why.slice(1)})`).join("; ")}. Your domain host or IT team sets these up.
                </p>
              )}
              {records && (
                <Details summary="Show technical details (DNS records)">
                  <ul className="space-y-2">
                    {records.map((r) => (
                      <li key={r.key} className="flex flex-wrap items-start gap-3">
                        <span className="w-16 font-mono text-small font-semibold text-ink">{r.name}</span>
                        <StatusBadge kind={r.rec.ok ? "pass" : "fail"} />
                        <span className="min-w-0 flex-1 font-mono text-small break-words text-muted">{r.rec.detail || "No details reported."}</span>
                      </li>
                    ))}
                  </ul>
                </Details>
              )}
            </div>
          );
        })}
        {free && <p className="text-small text-muted">Addresses on a free mail provider need nothing set up: the provider looks after these checks.</p>}
      </div>
    </Panel>
  );
}

function ImapForm({ start, onClose, onDone }: { start: string; onClose: () => void; onDone: () => void }) {
  const [address, setAddress] = useState(start);
  const [host, setHost] = useState("");
  const [port, setPort] = useState<993 | 143>(993);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const connect = useMutation({
    mutationFn: () => ok(client.POST("/api/mailboxes/imap", { body: { address: address.trim(), host: host.trim(), port, username: username.trim() || null, password } })),
    onSuccess: onDone,
  });
  return (
    <form
      className="mb-4 space-y-3 rounded-xl border border-line-strong bg-surface-2 p-4"
      onSubmit={(e) => {
        e.preventDefault();
        connect.mutate();
      }}
    >
      <h3 className="text-body font-semibold text-ink">Connect an IMAP mailbox</h3>
      <p className="text-small text-muted">Use an app password if your provider offers one. We sign in once to check the login and find the Drafts and Sent folders before saving anything.</p>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Email address">{(p) => <Input {...p} type="email" value={address} onChange={(e) => setAddress(e.target.value)} placeholder="you@example.com" autoFocus />}</Field>
        <Field label="User name" hint="Leave empty if it is the email address.">
          {(p) => <Input {...p} value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="off" />}
        </Field>
        <Field label="IMAP server">{(p) => <Input {...p} value={host} onChange={(e) => setHost(e.target.value)} placeholder="imap.example.com" />}</Field>
        <Field label="Port" hint={port === 993 ? "Encrypted" : "Upgraded to encrypted"}>
          {(p) => (
            <Select {...p} value={port} onChange={(e) => setPort(Number(e.target.value) as 993 | 143)}>
              <option value={993}>993</option>
              <option value={143}>143</option>
            </Select>
          )}
        </Field>
        <Field label="App password" className="sm:col-span-2">
          {(p) => <Input {...p} type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" />}
        </Field>
      </div>
      <Problem error={connect.error} />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="primary" busy={connect.isPending} disabled={!address.includes("@") || !host.trim() || !password} disabledReason="Fill in the address, server and password.">
          Test and connect
        </Button>
        <Button variant="tertiary" onClick={onClose} disabled={connect.isPending}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
