/**
 * Vendors and keys. Closed by default: one line per group of vendors, opened one at a time, so the
 * page does not start with a hundred controls. AI models live on their own page. A saved key is
 * masked: it can be replaced, tested, revealed (audited) or removed.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown } from "lucide-react";
import { Suspense, lazy, useId, useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { cx } from "../lib/cx";
import { credits, usd, wholeCredits } from "../lib/format";
import { Button, PageHeader } from "../ui/core";
import { Field, Input, Textarea } from "../ui/form";
import { Notice } from "../ui/Notice";
import { ConfirmDialog } from "../ui/overlay";
import { useParam } from "./nav";
import { Tabs } from "./analytics/ui";
import { Dialog, Gate, Pill, Problem, Section, Table, Td, Th, TypedConfirm, When, lines } from "./kit";

type Vendor = Schemas["VendorOut"];
type Slot = { vendor: Vendor; slot: number };
const SHOWN_KEYS = 5;
const KeysTab = lazy(() => import("./analytics/Keys")); // brings the chart library: only when the tab opens
const TABS = [
  { id: "vendors", label: "Vendors" },
  { id: "keys", label: "Keys" },
  { id: "caps", label: "Caps" },
] as const;
const path = (vendor: string) => ({ params: { path: { vendor } } });
const inSlot = (vendor: string, slot: number) => ({ params: { path: { vendor }, query: { slot } } });

/** One word for a vendor's state. "Needs check" when it is refused, paused or out of credit. */
function stateOf(v: Vendor): { tone: "good" | "attention" | "error" | "muted"; word: string } {
  if (v.paused_for_credit) return { tone: "error", word: "Out of credit" };
  if (v.paused) return { tone: "error", word: "Paused" };
  if (v.source === "none") return { tone: "muted", word: "Off" };
  if (v.key_refusals >= 3) return { tone: "attention", word: "Needs check: key refused" };
  return { tone: "good", word: "Live" };
}

export function VendorsPage() {
  const queryClient = useQueryClient();
  const vendors = useQuery({ queryKey: ["admin", "vendors"], queryFn: () => ok(client.GET("/api/admin/vendors")) });
  const [tab, setTab] = useParam("tab", "vendors");
  const current = TABS.some((t) => t.id === tab) ? tab : "vendors";
  const [revealing, setRevealing] = useState<Slot | null>(null);
  const [adding, setAdding] = useState<Vendor | null>(null);
  const [capping, setCapping] = useState<Vendor | null>(null);
  const [removing, setRemoving] = useState<Slot | null>(null);
  const [added, setAdded] = useState<string | null>(null);
  const [tested, setTested] = useState<Record<string, { ok: boolean | null; message: string }>>({});
  const refresh = (data: unknown) => queryClient.setQueryData(["admin", "vendors"], data);
  const test = useMutation({
    mutationFn: async ({ vendor, slot }: Slot) => ({ id: `${vendor.code}:${slot}`, result: await ok(client.POST("/api/admin/vendors/{vendor}/test", inSlot(vendor.code, slot))) }),
    onSuccess: ({ id, result }) => setTested((all) => ({ ...all, [id]: result })),
  });
  const remove = useMutation({
    mutationFn: ({ vendor, slot }: Slot) => ok(client.DELETE("/api/admin/vendors/{vendor}/key", inSlot(vendor.code, slot))),
    onSuccess: (data) => {
      setRemoving(null);
      refresh(data);
    },
  });
  const pause = useMutation({ mutationFn: (v: Vendor) => ok(client.PUT("/api/admin/vendors/{vendor}/paused", { ...path(v.code), body: { paused: !v.paused } })), onSuccess: refresh });
  const actions = { setRevealing, setAdding, setCapping, setRemoving, test, pause, tested };
  return (
    <>
      <PageHeader title="Vendors and keys" subtitle="The third-party services the platform pays for. A vendor can have many keys: one key is used until it is refused or out of credit, then the next, until every key has been tried. A new key reaches the worker on its next run; no restart. AI models are set up on their own page." />
      {added && <Notice tone="good" title={added} className="mb-3" />}
      <Problem error={pause.error ?? test.error} className="mb-3" />
      <Tabs tabs={TABS} value={current} onChange={setTab} label="Vendors and keys" panelId="vendors-panel" />
      <div id="vendors-panel" role="tabpanel" aria-labelledby={`vendors-panel-tab-${current}`} tabIndex={-1} className="pt-4">
      {current === "keys" && (
        <Suspense fallback={<div role="status" className="text-body text-muted">Loading the charts…</div>}>
          <KeysTab />
        </Suspense>
      )}
      {current === "caps" && <Gate query={vendors} rows={4}>{(data) => <CapsTable vendors={data.vendors} onChange={setCapping} />}</Gate>}
      {current === "vendors" && <Gate query={vendors} rows={5}>
        {(data) => {
          const groups = new Map<string, Vendor[]>();
          for (const v of data.vendors) groups.set(v.role, [...(groups.get(v.role) ?? []), v]);
          const check = data.vendors.filter((v) => stateOf(v).tone === "attention" || stateOf(v).tone === "error").length;
          return (
            <div className="space-y-3">
              <p className="text-body text-muted">
                {data.vendors.length} vendors in {groups.size} groups · {check === 0 ? "none needs a check" : `${check} need a check`}
              </p>
              {[...groups].map(([role, list]) => (
                <Group key={role} role={role} vendors={list} {...actions} />
              ))}
              <FreeServices services={data.free_services ?? []} />
            </div>
          );
        }}
      </Gate>}
      </div>
      {adding && (
        <AddKeys
          vendor={adding}
          onClose={() => setAdding(null)}
          onDone={(data) => {
            refresh(data);
            setAdded(`${adding.name}: ${data.added} ${data.added === 1 ? "key" : "keys"} added${data.already_there ? `; ${data.already_there} ${data.already_there === 1 ? "was" : "were"} already there` : ""}.`);
            setAdding(null);
          }}
        />
      )}
      {revealing && <RevealKey target={revealing} onClose={() => setRevealing(null)} />}
      {capping && <CapDialog vendor={capping} onClose={() => setCapping(null)} onDone={(data) => { refresh(data); setCapping(null); }} />}
      <ConfirmDialog open={Boolean(removing)} title={`Remove ${removing?.vendor.name ?? ""} key ${removing?.slot ?? ""}?`} confirmLabel="Remove the key" danger busy={remove.isPending} onCancel={() => setRemoving(null)} onConfirm={() => removing && remove.mutate(removing)}>
        The platform stops using this key now and it leaves this list. To use it again, add it again.
        <Problem error={remove.error} className="mt-2" />
      </ConfirmDialog>
    </>
  );
}

/** Every vendor's monthly cap in one table: what it has used, the cap, and a button to change it. */
function CapsTable({ vendors, onChange }: { vendors: Vendor[]; onChange: (v: Vendor) => void }) {
  return (
    <Table>
      <thead>
        <tr>
          <Th>Vendor</Th>
          <Th className="text-right">Used this month</Th>
          <Th className="text-right">Cap</Th>
          <Th>State</Th>
          <Th className="text-right">Action</Th>
        </tr>
      </thead>
      <tbody>
        {vendors.map((v) => (
          <tr key={v.code}>
            <Td label="Vendor" className="font-semibold">{v.name}</Td>
            <Td label="Used this month" className="tnum text-right">{credits(v.credits_milli)}</Td>
            <Td label="Cap" className="tnum text-right">{v.cap_credits != null ? wholeCredits(v.cap_credits) : "No cap"}</Td>
            <Td label="State"><Pill tone={stateOf(v).tone}>{stateOf(v).word}</Pill></Td>
            <Td label="Action" className="text-right">
              <Button variant="tertiary" size="sm" onClick={() => onChange(v)}>{v.cap_credits != null ? "Change cap" : "Set cap"}</Button>
            </Td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}

type Actions = {
  setRevealing: (s: Slot) => void;
  setAdding: (v: Vendor) => void;
  setCapping: (v: Vendor) => void;
  setRemoving: (s: Slot) => void;
  test: { mutate: (s: Slot) => void; isPending: boolean; variables?: Slot };
  pause: { mutate: (v: Vendor) => void };
  tested: Record<string, { ok: boolean | null; message: string }>;
};

/** A group of vendors that do the same job: one line when closed, the vendors when open. Opens by itself when it has keys or needs a check. */
function Group({ role, vendors, ...actions }: { role: string; vendors: Vendor[] } & Actions) {
  const bad = vendors.filter((v) => ["attention", "error"].includes(stateOf(v).tone)).length;
  // Open at first when it holds keys or something needs a check; groups with nothing set up stay one line.
  const [open, setOpen] = useState(() => bad > 0 || vendors.some((v) => v.keys.length > 0));
  const id = useId();
  return (
    <section className="card">
      <button type="button" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)} className="flex min-h-12 w-full items-center gap-3 rounded-card px-5 py-3 text-left hover:bg-surface-2">
        <ChevronDown className={cx("size-4 shrink-0 transition-transform duration-150", !open && "-rotate-90")} aria-hidden />
        <span className="min-w-0 flex-1">
          <span className="block text-heading font-semibold text-ink">{role}</span>
          <span className="block text-small text-muted">{vendors.map((v) => v.name).join(", ")}</span>
        </span>
        {bad > 0 ? <Pill tone="attention">{bad} need a check</Pill> : <Pill tone="good">OK</Pill>}
      </button>
      {open && (
        <div id={id} className="space-y-4 border-t border-line p-5">
          {vendors.map((v) => (
            <VendorBlock key={v.code} v={v} {...actions} />
          ))}
        </div>
      )}
    </section>
  );
}

function VendorBlock({ v, setRevealing, setAdding, setCapping, setRemoving, test, pause, tested }: { v: Vendor } & Actions) {
  const [all, setAll] = useState(false);
  const state = stateOf(v);
  const busy = (slot: number) => test.isPending && test.variables?.vendor.code === v.code && test.variables.slot === slot;
  const result = (slot: number) => {
    const r = tested[`${v.code}:${slot}`];
    return r ? <div role="status" className={cx("mt-1 text-small", r.ok === false ? "text-error" : r.ok ? "text-good" : "text-muted")}>{r.message}</div> : null;
  };
  return (
    <div className="rounded-xl border border-line p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="text-body font-semibold text-ink">{v.name}</h3>
          <Pill tone={state.tone}>{state.word}</Pill>
        </div>
        <div className="flex flex-wrap items-center gap-1">
          <Button variant="secondary" size="sm" onClick={() => setAdding(v)}>{v.keys.length ? "Add keys" : "Add key"}</Button>
          {v.source !== "none" && <Button variant="tertiary" size="sm" onClick={() => pause.mutate(v)}>{v.paused ? "Resume" : "Pause"}</Button>}
        </div>
      </div>
      {v.note && <p className="mt-1 text-small text-muted">{v.note}</p>}
      <div className="tnum mt-1 text-small text-muted">
        {credits(v.credits_milli)} this month{v.cap_credits != null ? ` of a cap of ${wholeCredits(v.cap_credits)}` : ""} · {usd(v.cost_micro_usd)} billed (staff only)
        {v.balance != null && <span className={v.balance <= 0 ? "font-semibold text-error" : undefined}> · {v.balance.toLocaleString()} {v.balance_unit} left{v.balance_note ? `, ${v.balance_note}` : ""}</span>}
        {" · "}
        <button type="button" onClick={() => setCapping(v)} className="min-h-6 font-semibold text-primary hover:underline">{v.cap_credits != null ? "Change cap" : "Set cap"}</button>
      </div>
      {v.key_refusals > 0 && <div className="mt-1 text-small text-error">Refused {v.key_refusals} times in the last day.</div>}
      {v.paused_for_credit && <div className="mt-1 text-small text-muted">Paused by itself; resumes when it has credit.</div>}
      {v.keys.length === 0 ? (
        <div className="mt-3 text-small text-muted">
          <span className="font-mono">{v.key}</span>
          {v.source === "environment" && " · from the environment"}
          {v.source === "environment" && v.can_test && (
            <Button variant="tertiary" size="sm" busy={busy(1)} onClick={() => test.mutate({ vendor: v, slot: 1 })}>Test</Button>
          )}
          {result(1)}
        </div>
      ) : (
        <ul className="mt-3 divide-y divide-line">
          {(all ? v.keys : v.keys.slice(0, SHOWN_KEYS)).map((k) => (
            <li key={k.slot} className="py-2">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="font-mono text-small">{k.key}</span>
                <span className="text-small text-muted">key {k.slot} · <When iso={k.set_at} /></span>
                {k.balance && <span className={cx("text-small", k.state === "ok" ? "text-muted" : "font-semibold text-error")}>{k.balance}</span>}
                <span className="ml-auto flex flex-wrap items-center gap-0.5">
                  <Button variant="tertiary" size="sm" onClick={() => setRevealing({ vendor: v, slot: k.slot })} title="Shows the full key. Recorded in the audit log.">Reveal</Button>
                  {v.can_test && <Button variant="tertiary" size="sm" busy={busy(k.slot)} onClick={() => test.mutate({ vendor: v, slot: k.slot })} title="Makes one small real call to check the key works">Test</Button>}
                  <Button variant="tertiary" size="sm" onClick={() => setRemoving({ vendor: v, slot: k.slot })}><span className="text-error">Remove</span></Button>
                </span>
              </div>
              {result(k.slot)}
            </li>
          ))}
          {v.keys.length > SHOWN_KEYS && (
            <li className="py-2">
              <button type="button" onClick={() => setAll(!all)} className="min-h-6 text-small font-semibold text-primary hover:underline">{all ? "Show fewer" : `Show all ${v.keys.length} keys`}</button>
            </li>
          )}
        </ul>
      )}
    </div>
  );
}

const FREE_NAMES: Record<string, string> = {
  github: "GitHub (job seekers' accounts)",
  job_boards: "Job boards (open roles)",
  yc_directory: "Y Combinator directory",
  techeu: "Tech.eu",
  hn_hiring: "HN Who is hiring",
  hiring_boards: "Company job boards",
  directory: "Our lead directory",
  gleif: "GLEIF (company register)",
};

function FreeServices({ services }: { services: Schemas["FreeServiceOut"][] }) {
  return (
    <Section fold title="Free services" subtitle="They cost nothing and have no key. The last 24 hours, all customers.">
      <Table>
        <thead>
          <tr>
            <Th>Service</Th>
            <Th className="text-right">Calls</Th>
            <Th className="text-right">Errors</Th>
          </tr>
        </thead>
        <tbody>
          {services.map((s) => (
            <tr key={s.name}>
              <Td label="Service" className="font-medium">{FREE_NAMES[s.name] ?? s.name}</Td>
              <Td label="Calls" className="tnum text-right">{s.calls_24h}</Td>
              <Td label="Errors" className={cx("tnum text-right", s.errors_24h ? "font-semibold text-error" : "text-muted")}>{s.errors_24h}</Td>
            </tr>
          ))}
        </tbody>
      </Table>
    </Section>
  );
}

function AddKeys({ vendor, onClose, onDone }: { vendor: Vendor; onClose: () => void; onDone: (data: Schemas["KeysAddedOut"]) => void }) {
  const [text, setText] = useState("");
  const keys = lines(text);
  const save = useMutation({ mutationFn: () => ok(client.POST("/api/admin/vendors/{vendor}/keys", { ...path(vendor.code), body: { keys } })), onSuccess: onDone });
  return (
    <Dialog
      title={`Add ${vendor.name} keys`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="primary" busy={save.isPending} disabled={keys.length === 0} onClick={() => save.mutate()}>{keys.length > 1 ? `Add ${keys.length} keys` : "Add key"}</Button>
        </>
      }
    >
      {vendor.note && <p className="mb-3 text-small text-muted">{vendor.note}</p>}
      <Field label="Keys, one per line" hint="Each key gets its own slot, stored encrypted and never shown again. A key the vendor already has is skipped.">
        {(p) => <Textarea {...p} rows={6} autoComplete="off" spellCheck={false} value={text} onChange={(e) => setText(e.target.value)} className="font-mono" />}
      </Field>
      <Problem error={save.error} />
    </Dialog>
  );
}

/** The full key, fetched as soon as it opens. Every reveal is written to the audit log by the server. */
function RevealKey({ target, onClose }: { target: Slot; onClose: () => void }) {
  const [confirmed, setConfirmed] = useState(false);
  if (!confirmed)
    return (
      <TypedConfirm title={`Reveal ${target.vendor.name} key ${target.slot}?`} typed="reveal" confirmLabel="Show the key" onConfirm={() => setConfirmed(true)} onCancel={onClose}>
        The full key is shown on screen and this is recorded in the audit log with your name.
      </TypedConfirm>
    );
  return <RevealKeyShown target={target} onClose={onClose} />;
}

function RevealKeyShown({ target, onClose }: { target: Slot; onClose: () => void }) {
  const { vendor, slot } = target;
  const reveal = useQuery({ queryKey: ["reveal", vendor.code, slot], gcTime: 0, staleTime: Infinity, retry: false, refetchOnWindowFocus: false, refetchOnReconnect: false, queryFn: () => ok(client.POST("/api/admin/vendors/{vendor}/reveal", inSlot(vendor.code, slot))) });
  return (
    <Dialog title={`${vendor.name} key ${slot}`} onClose={onClose} footer={<Button variant="primary" onClick={onClose}>Done</Button>}>
      <Notice tone="warn" title="This view is recorded in the audit log." />
      {reveal.isPending ? (
        <p className="text-small text-muted">Loading the key…</p>
      ) : reveal.isError ? (
        <Problem error={reveal.error} />
      ) : (
        <code className="block rounded-lg border border-line bg-surface-2 p-3 font-mono text-small break-all text-ink select-all">{reveal.data.key}</code>
      )}
    </Dialog>
  );
}

function CapDialog({ vendor, onClose, onDone }: { vendor: Vendor; onClose: () => void; onDone: (data: unknown) => void }) {
  const [cap, setCap] = useState(vendor.cap_credits == null ? "" : String(vendor.cap_credits));
  const save = useMutation({
    mutationFn: () => ok(client.PUT("/api/admin/vendors/{vendor}/cap", { ...path(vendor.code), body: { cap_credits: cap.trim() === "" ? null : Math.max(0, Math.round(Number(cap))) } })),
    onSuccess: onDone,
  });
  return (
    <Dialog
      title={`Monthly cap for ${vendor.name}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="primary" busy={save.isPending} onClick={() => save.mutate()}>Save</Button>
        </>
      }
    >
      <Field label="Cap in AI credits" hint="When this month's calls to it reach the cap, across every customer, the vendor is paused and staff are emailed. Empty: no cap.">
        {(p) => <Input {...p} type="number" min={0} step="100" value={cap} onChange={(e) => setCap(e.target.value)} className="w-40" />}
      </Field>
      <Problem error={save.error} />
    </Dialog>
  );
}
