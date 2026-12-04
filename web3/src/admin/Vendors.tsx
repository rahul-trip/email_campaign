import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { Button, Callout, Card, Dialog, Field, Input, Textarea, PageHeader, Problem, QueryState, StackTable, Table, Td, Th } from "../ui/compat";
import { credits, usd, wholeCredits } from "../lib/format";
import { Pill, When } from "./bits";
import { ModelsCard } from "./Models";

type Vendor = Schemas["VendorOut"];
type Slot = { vendor: Vendor; slot: number };
const SHOWN_KEYS = 5; // a long list of keys folds after this many
const path = (vendor: string) => ({ params: { path: { vendor } } });
const inSlot = (vendor: string, slot: number) => ({ params: { path: { vendor }, query: { slot } } });
const lines = (text: string) => text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);

export function VendorsPage() {
  const queryClient = useQueryClient();
  const vendors = useQuery({ queryKey: ["admin", "vendors"], queryFn: () => ok(client.GET("/api/admin/vendors")) });
  const [replacing, setReplacing] = useState<Slot | null>(null);
  const [adding, setAdding] = useState<Vendor | null>(null);
  const [added, setAdded] = useState<string | null>(null);
  const [unfolded, setUnfolded] = useState<Record<string, boolean>>({});
  const [tested, setTested] = useState<Record<string, { ok: boolean | null; message: string }>>({});
  const test = useMutation({
    mutationFn: async ({ vendor, slot }: Slot) => ({
      id: `${vendor.code}:${slot}`,
      result: await ok(client.POST("/api/admin/vendors/{vendor}/test", inSlot(vendor.code, slot))),
    }),
    onSuccess: ({ id, result }) => setTested((all) => ({ ...all, [id]: result })),
  });
  const [capping, setCapping] = useState<Vendor | null>(null);
  const [revealed, setRevealed] = useState<{ vendor: Vendor; slot: number; key: string } | null>(null);
  const refresh = (data: unknown) => queryClient.setQueryData(["admin", "vendors"], data);
  const rollback = useMutation({ mutationFn: ({ vendor, slot }: Slot) => ok(client.POST("/api/admin/vendors/{vendor}/rollback", inSlot(vendor.code, slot))), onSuccess: refresh });
  const remove = useMutation({
    mutationFn: ({ vendor, slot }: Slot) => ok(client.DELETE("/api/admin/vendors/{vendor}/key", inSlot(vendor.code, slot))),
    onSuccess: refresh,
  });
  const pause = useMutation({
    mutationFn: (v: Vendor) => ok(client.PUT("/api/admin/vendors/{vendor}/paused", { ...path(v.code), body: { paused: !v.paused } })),
    onSuccess: refresh,
  });
  const reveal = useMutation({
    mutationFn: async ({ vendor, slot }: Slot) => ({ vendor, slot, key: (await ok(client.POST("/api/admin/vendors/{vendor}/reveal", inSlot(vendor.code, slot)))).key }),
    onSuccess: setRevealed,
  });
  const busy = (m: { isPending: boolean; variables?: Slot }, v: Vendor, slot: number) => m.isPending && m.variables?.vendor.code === v.code && m.variables.slot === slot;
  const result = (v: Vendor, slot: number) => {
    const r = tested[`${v.code}:${slot}`];
    return r ? (
      <div role="status" className={`mt-1 max-w-64 text-label ${r.ok === false ? "text-error" : r.ok ? "text-good" : "text-muted"}`}>
        {r.message}
      </div>
    ) : null;
  };
  return (
    <>
      <PageHeader
        title="Vendors and keys"
        subtitle="The third-party services the platform pays for. A vendor can have as many keys as you add: each call uses one at random and skips a key that is refused, rate limited or out of credit. A new key reaches the worker on its next run; no restart."
      />
      {added && (
        <Callout tone="good" className="mb-3">
          {added}
        </Callout>
      )}
      <Problem error={rollback.error ?? remove.error ?? pause.error ?? reveal.error ?? test.error} className="mb-3" />
      <QueryState query={vendors} rows={6} shape="table">
        {(data) => (
          <div className="space-y-4">
            <StackTable tour="admin-vendors">
                <thead>
                  <tr>
                    <Th>Vendor</Th>
                    <Th>Does</Th>
                    <Th>Keys</Th>
                    <Th>AI credits this month</Th>
                    <Th>Status</Th>
                    <Th />
                  </tr>
                </thead>
                <tbody>
                  {data.vendors.map((v) => (
                    <tr key={v.code} className="align-top">
                      <Td className="font-medium">{v.name}</Td>
                      <Td label="Does" className="text-muted">{v.role}</Td>
                      <Td label="Keys" className="text-small">
                        {v.keys.length === 0 ? (
                          <div>
                            <span className="font-mono">{v.key}</span>
                            {v.source === "environment" && <span className="ml-2 text-label text-muted">from the environment</span>}
                            {v.source === "environment" && v.can_test && (
                              <Button size="sm" variant="ghost" className="ml-1" busy={busy(test, v, 1)} onClick={() => test.mutate({ vendor: v, slot: 1 })} title="Makes one small real call to check the key works">
                                Test
                              </Button>
                            )}
                            {result(v, 1)}
                          </div>
                        ) : (
                          <ul className="space-y-1">
                            {v.keys.length > 1 && (
                              <li className="text-label text-muted">
                                {v.keys.length} keys · each call uses one at random
                              </li>
                            )}
                            {(unfolded[v.code] ? v.keys : v.keys.slice(0, SHOWN_KEYS)).map((k) => (
                              <li key={k.slot}>
                                <div className="flex flex-wrap items-center gap-1 whitespace-nowrap">
                                  <span className="font-mono">{k.key}</span>
                                  <span className="text-label text-muted">
                                    key {k.slot} · <When iso={k.set_at} />
                                  </span>
                                  {k.balance && (
                                    <span className={k.state === "ok" ? "text-label text-muted" : "text-label font-semibold text-error"}>
                                      {k.balance}
                                    </span>
                                  )}
                                  <Button size="sm" variant="ghost" onClick={() => setReplacing({ vendor: v, slot: k.slot })}>
                                    Replace
                                  </Button>
                                  {v.can_test && (
                                    <Button size="sm" variant="ghost" busy={busy(test, v, k.slot)} onClick={() => test.mutate({ vendor: v, slot: k.slot })} title="Makes one small real call to check the key works">
                                      Test
                                    </Button>
                                  )}
                                  <Button size="sm" variant="ghost" busy={busy(reveal, v, k.slot)} onClick={() => reveal.mutate({ vendor: v, slot: k.slot })}>
                                    Reveal
                                  </Button>
                                  {k.can_roll_back && (
                                    <Button size="sm" variant="ghost" onClick={() => rollback.mutate({ vendor: v, slot: k.slot })}>
                                      Roll back
                                    </Button>
                                  )}
                                  <Button size="sm" variant="ghost" busy={busy(remove, v, k.slot)} onClick={() => remove.mutate({ vendor: v, slot: k.slot })} title="Stops using this key. It can be rolled back for 30 days.">
                                    Remove
                                  </Button>
                                </div>
                                {result(v, k.slot)}
                              </li>
                            ))}
                            {v.keys.length > SHOWN_KEYS && (
                              <li>
                                <button type="button" className="text-label text-primary hover:underline" onClick={() => setUnfolded((all) => ({ ...all, [v.code]: !all[v.code] }))}>
                                  {unfolded[v.code] ? "Show fewer" : `Show all ${v.keys.length} keys`}
                                </button>
                              </li>
                            )}
                          </ul>
                        )}
                      </Td>
                      <Td label="AI credits this month" className="text-small md:whitespace-nowrap">
                        {credits(v.credits_milli)}
                        {v.cap_credits != null ? ` of ${wholeCredits(v.cap_credits)}` : ""}
                        <span className="block text-label text-muted">{usd(v.cost_micro_usd)} billed</span>
                        {v.balance != null && (
                          <span className={v.balance <= 0 ? "block text-label font-semibold text-error" : "block text-label text-muted"} title="From the vendor's own account page: it is free to ask and is checked about every ten minutes">
                            {v.balance.toLocaleString()} {v.balance_unit} left{v.balance_note ? `, ${v.balance_note}` : ""}
                          </span>
                        )}
                        <button type="button" className="ml-2 text-primary hover:underline" onClick={() => setCapping(v)}>
                          {v.cap_credits != null ? "Change cap" : "Set cap"}
                        </button>
                      </Td>
                      <Td label="Status">
                        {v.paused_for_credit ? <Pill tone="error">out of credit</Pill> : v.paused ? <Pill tone="error">paused</Pill> : v.source === "none" ? <Pill tone="muted">off</Pill> : v.key_refusals >= 3 ? <Pill tone="error">key refused</Pill> : <Pill tone="good">live</Pill>}
                        {v.key_refusals > 0 && <div className="mt-1 text-label text-error">refused {v.key_refusals}× in the last day</div>}
                        {v.paused_for_credit && <div className="mt-1 text-label text-muted">paused by itself; resumes when it has credit</div>}
                      </Td>
                      <Td className="flex flex-wrap gap-1 md:table-cell md:space-x-1 md:text-right md:whitespace-nowrap">
                        <Button size="sm" variant="secondary" onClick={() => setAdding(v)}>
                          {v.keys.length ? "Add keys" : "Add key"}
                        </Button>
                        {v.source !== "none" && (
                          <Button size="sm" variant="ghost" onClick={() => pause.mutate(v)}>
                            {v.paused ? "Resume" : "Pause"}
                          </Button>
                        )}
                      </Td>
                    </tr>
                  ))}
                </tbody>
            </StackTable>
            <FreeServices services={data.free_services ?? []} />
            <ModelsCard data={data} onSaved={refresh} />
            <LlmCard llm={data.llm} charges={data.llm_charges} onSaved={refresh} />
          </div>
        )}
      </QueryState>
      {adding && (
        <AddKeys
          vendor={adding}
          onClose={() => setAdding(null)}
          onDone={(data) => {
            refresh(data);
            setAdding(null);
            setAdded(
              `${adding.name}: ${data.added} key${data.added === 1 ? "" : "s"} added` +
                (data.already_there ? `; ${data.already_there} ${data.already_there === 1 ? "was" : "were"} already there` : "") +
                ".",
            );
          }}
        />
      )}
      {replacing && <ReplaceKey target={replacing} onClose={() => setReplacing(null)} onDone={(data) => { refresh(data); setReplacing(null); }} />}
      {capping && <CapDialog vendor={capping} onClose={() => setCapping(null)} onDone={(data) => { refresh(data); setCapping(null); }} />}
      {revealed && (
        <Dialog title={`${revealed.vendor.name} key ${revealed.slot}`} onClose={() => setRevealed(null)} footer={<Button onClick={() => setRevealed(null)}>Done</Button>}>
          <Callout tone="attention">This view is recorded in the audit log.</Callout>
          <code className="block break-all rounded-lg bg-surface-2 p-3 font-mono text-small">{revealed.key}</code>
        </Dialog>
      )}
    </>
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
};

/** Services that cost nothing and have no key here: only whether they answer. */
function FreeServices({ services }: { services: Schemas["FreeServiceOut"][] }) {
  return (
    <Card title="Free services" subtitle="They cost nothing and have no key to manage here. The last 24 hours, all customers.">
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
              <Td className="font-medium">{FREE_NAMES[s.name] ?? s.name}</Td>
              <Td className="tnum text-right">{s.calls_24h}</Td>
              <Td className={s.errors_24h ? "tnum text-right font-semibold text-error" : "tnum text-right text-muted"}>{s.errors_24h}</Td>
            </tr>
          ))}
        </tbody>
      </Table>
    </Card>
  );
}

function AddKeys({ vendor, onClose, onDone }: { vendor: Vendor; onClose: () => void; onDone: (data: Schemas["KeysAddedOut"]) => void }) {
  const [text, setText] = useState("");
  const keys = lines(text);
  const save = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/vendors/{vendor}/keys", { ...path(vendor.code), body: { keys } })),
    onSuccess: onDone,
  });
  return (
    <Dialog
      title={`Add ${vendor.name} keys`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={save.isPending} disabled={keys.length === 0} onClick={() => save.mutate()}>
            {keys.length > 1 ? `Add ${keys.length} keys` : "Add key"}
          </Button>
        </>
      }
    >
      <Field label="Keys, one per line" hint="Each key gets its own slot, stored encrypted. There is no limit; a key the vendor already has is skipped. Each call uses one key at random.">
        <Textarea rows={8} autoComplete="off" spellCheck={false} value={text} onChange={(e) => setText(e.target.value)} className="w-full font-mono text-small" />
      </Field>
      <Problem error={save.error} />
    </Dialog>
  );
}

function ReplaceKey({ target, onClose, onDone }: { target: Slot; onClose: () => void; onDone: (data: unknown) => void }) {
  const { vendor, slot } = target;
  const [key, setKey] = useState("");
  const save = useMutation({
    mutationFn: () => ok(client.PUT("/api/admin/vendors/{vendor}/key", { ...inSlot(vendor.code, slot), body: { key } })),
    onSuccess: onDone,
  });
  const exists = vendor.keys.some((k) => k.slot === slot);
  return (
    <Dialog
      title={`${exists ? "Replace" : "Add"} ${vendor.name} key ${slot}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={save.isPending} disabled={key.trim().length < 8} onClick={() => save.mutate()}>
            Save key
          </Button>
        </>
      }
    >
      <Field label="New key" hint="Stored encrypted. The previous key is kept for 30 days so you can roll back.">
        <Input type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} className="w-full" />
      </Field>
      <Problem error={save.error} />
    </Dialog>
  );
}

const LLM_LABELS: [string, string][] = [
  ["llm_provider", "Provider"],
  ["llm_base_url", "Base URL"],
  ["llm_model", "Model"],
  ["llm_copy_model", "Writer model (blank: same)"],
  ["llm_extract_model", "Research model (blank: same)"],
  ["llm_temperature", "Temperature"],
  ["llm_max_tokens", "Max tokens"],
];

type Charge = Schemas["LlmChargeOut"];
type ChargeRow = { model: string; input: string; output: string };

/** The models in use, each with its charge (or a blank row to fill in), then any others set. */
function chargeRows(llm: Record<string, string | number>, charges: Charge[]): ChargeRow[] {
  const inUse = [String(llm.llm_model ?? ""), String(llm.llm_copy_model ?? ""), String(llm.llm_extract_model ?? "")].filter(Boolean);
  const models = [...new Set([...inUse, ...charges.map((c) => c.model)])];
  return models.map((model) => {
    const found = charges.find((c) => c.model === model);
    return { model, input: found ? String(found.per_million_input) : "", output: found ? String(found.per_million_output) : "" };
  });
}

function LlmCard({ llm, charges, onSaved }: { llm: Record<string, string | number>; charges: Charge[]; onSaved: (data: unknown) => void }) {
  const [form, setForm] = useState<Record<string, string>>(Object.fromEntries(Object.entries(llm).map(([k, v]) => [k, String(v)])));
  const [rows, setRows] = useState<ChargeRow[]>(() => chargeRows(llm, charges));
  const priced = rows.filter((r) => r.model.trim() && r.input.trim() !== "" && r.output.trim() !== "");
  const setRow = (i: number, change: Partial<ChargeRow>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...change } : r)));
  const save = useMutation({
    mutationFn: () =>
      ok(
        client.PATCH("/api/admin/vendors/llm", {
          body: {
            llm_provider: form.llm_provider,
            llm_base_url: form.llm_base_url,
            llm_model: form.llm_model,
            llm_copy_model: form.llm_copy_model,
            llm_extract_model: form.llm_extract_model,
            llm_temperature: Number(form.llm_temperature),
            llm_max_tokens: Number(form.llm_max_tokens),
            charges: priced.map((r) => ({ model: r.model.trim(), per_million_input: Number(r.input), per_million_output: Number(r.output) })),
          },
        }),
      ),
    onSuccess: onSaved,
  });
  return (
    <Card collapsible defaultOpen={false} title="Environment settings and other charges" subtitle="Used only while no default model is chosen above, and for charges of models not in the list. The key is the Language model row above.">
      <div className="grid gap-3 sm:grid-cols-2">
        {LLM_LABELS.map(([name, label]) => (
          <Field key={name} label={label}>
            <Input value={form[name] ?? ""} onChange={(e) => setForm({ ...form, [name]: e.target.value })} className="w-full" />
          </Field>
        ))}
      </div>
      <div className="mt-5 space-y-2">
        <h3 className="text-small font-semibold text-ink">Each model's charge, in AI credits</h3>
        <p className="text-small text-muted">Per million tokens sent to the model (input) and written by it (output). Kept for reference: customers pay per lead, so model calls use no AI credits.</p>
        <Table>
          <thead>
            <tr>
              <Th>Model</Th>
              <Th>Input, per million tokens</Th>
              <Th>Output, per million tokens</Th>
              <Th />
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                <Td>
                  <Input aria-label="Model" value={r.model} onChange={(e) => setRow(i, { model: e.target.value })} className="w-full font-mono" />
                </Td>
                <Td>
                  <Input aria-label="Input credits per million tokens" type="number" min={0} step="1" value={r.input} onChange={(e) => setRow(i, { input: e.target.value })} className="w-32" />
                </Td>
                <Td>
                  <Input aria-label="Output credits per million tokens" type="number" min={0} step="1" value={r.output} onChange={(e) => setRow(i, { output: e.target.value })} className="w-32" />
                </Td>
                <Td className="text-right">
                  <Button size="sm" variant="ghost" onClick={() => setRows(rows.filter((_, j) => j !== i))}>
                    Remove
                  </Button>
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
        <Button size="sm" variant="secondary" onClick={() => setRows([...rows, { model: "", input: "", output: "" }])}>
          Add a model
        </Button>
      </div>
      <div className="mt-4 flex items-center gap-3">
        <Button busy={save.isPending} onClick={() => save.mutate()}>
          Save
        </Button>
        {save.isSuccess && <span className="text-small text-muted">Saved. The worker uses it on its next run.</span>}
      </div>
      <Problem error={save.error} className="mt-3" />
    </Card>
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
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={save.isPending} onClick={() => save.mutate()}>
            Save
          </Button>
        </>
      }
    >
      <Field label="Cap in AI credits" hint="When this month's calls to it reach it, across every customer, the vendor is paused and staff are emailed. Empty: no cap.">
        <Input type="number" min={0} step="100" value={cap} onChange={(e) => setCap(e.target.value)} className="w-40" />
      </Field>
      <Problem error={save.error} />
    </Dialog>
  );
}
