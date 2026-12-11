/**
 * AI models, set up in ONE place (any platform admin): the models staff add, which one is the default and
 * which write or read, a test call, and the environment fallback in a closed section.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { ApiProblem, client, ok, type Schemas } from "../api/client";
import { Button, PageHeader } from "../ui/core";
import { Field, Input, Select } from "../ui/form";
import { Notice } from "../ui/Notice";
import { ConfirmDialog } from "../ui/overlay";
import { SLOT_ORDER, SLOTS, WORDS, type SlotKey } from "./modelAdvice.data";
import { suggest, usedBy, warnings, type Choices } from "../lib/modelAdvice";
import { Dialog, Gate, Pill, Problem, Saved, Section, Table, Td, Th } from "./kit";

type Listing = Schemas["VendorsOut"];
type Model = Schemas["LlmModelOut"];
type ModelIn = Schemas["LlmModelIn"];
type Charge = Schemas["LlmChargeOut"];

const PROVIDER_LABEL: Record<string, string> = {
  openai_compatible: "OpenAI-compatible (DeepInfra, Groq, Together, OpenRouter, vLLM)",
  openai: "OpenAI",
  anthropic: "Anthropic",
  gemini: "Google Gemini",
  ollama: "Ollama (own server)",
  github_copilot: "GitHub Copilot",
};

export function ModelsPage() {
  // Every platform admin may set up models (the server's ADMIN_KEYS), as in web3.
  const vendors = useQuery({ queryKey: ["admin", "vendors"], queryFn: () => ok(client.GET("/api/admin/vendors")) });
  return (
    <>
      <PageHeader title="AI models" subtitle="Every model call uses the default model unless another is chosen for writing or research. The writing model is sent a job seeker's résumé. A change applies from the next call; no restart." />
      <Gate query={vendors} rows={4}>{(data) => <Body data={data} />}</Gate>
    </>
  );
}

function Body({ data }: { data: Listing }) {
  const queryClient = useQueryClient();
  const save = (next: unknown) => queryClient.setQueryData(["admin", "vendors"], next);
  const { models, default_model: current, writer_model: writer, extract_model: reader, draft_model: drafter } = data;
  const saved: Choices = { default: current, writer, extract: reader, draft: drafter, screening: data.screening_model, planning: data.planning_model, brief: data.brief_model };
  const [editing, setEditing] = useState<Model | "new" | "current" | { copyOf: Model } | null>(null);
  const [removing, setRemoving] = useState<Model | null>(null);
  const [tested, setTested] = useState<Record<string, { ok: boolean | null; message: string }>>({});
  const [chosen, setChosen] = useState({ default_model: current, writer_model: writer, extract_model: reader, draft_model: drafter, screening_model: data.screening_model, planning_model: data.planning_model, brief_model: data.brief_model });
  const slotOf = (c: typeof chosen): Choices => ({ default: c.default_model, writer: c.writer_model, extract: c.extract_model, draft: c.draft_model, screening: c.screening_model, planning: c.planning_model, brief: c.brief_model });
  const picks = slotOf(chosen);
  const dirty = SLOT_ORDER.some((k) => picks[k] !== saved[k]);
  const KEY: Record<SlotKey, keyof typeof chosen> = { default: "default_model", writer: "writer_model", extract: "extract_model", draft: "draft_model", screening: "screening_model", planning: "planning_model", brief: "brief_model" };
  const choose = useMutation({ mutationFn: () => ok(client.PUT("/api/admin/models/default", { body: chosen })), onSuccess: save });
  const remove = useMutation({
    mutationFn: (code: string) => ok(client.DELETE("/api/admin/models/{code}", { params: { path: { code } } })),
    onSuccess: (next) => {
      setRemoving(null);
      save(next);
    },
  });
  const test = useMutation({
    mutationFn: async (code: string) => ({ code, result: await ok(client.POST("/api/admin/models/{code}/test", { params: { path: { code } } })) }),
    onSuccess: ({ code, result }) => setTested((all) => ({ ...all, [code]: result })),
  });
  const fallback = `${data.llm.llm_provider ?? ""} · ${data.llm.llm_model ?? ""}`;
  const options = (blank: string, slot?: SlotKey) => {
    const best = slot ? suggest(slot, models, chosen.default_model)?.code : undefined;
    return (
      <>
        <option value="">{blank}</option>
        {models.map((m) => (
          <option key={m.code} value={m.code}>{m.label}{m.code === best ? ` (${WORDS.suggested})` : ""}</option>
        ))}
      </>
    );
  };
  /** The advice under one slot's select: the recommendation and its reason, a Suggested badge, warnings. */
  const advice = (slot: SlotKey) => {
    const a = SLOTS[slot];
    const best = suggest(slot, models, chosen.default_model);
    const warn = warnings(slot, picks, models);
    return (
      <span className="mt-1 block space-y-1 text-label text-muted" data-slot={slot}>
        <span className="block">{a.recommended} {a.reason}</span>
        {a.tier === "small" && (best ? (
          <span className="block"><span title={best.reason}><Pill tone="good">{WORDS.suggested}</Pill></span> {models.find((m) => m.code === best.code)?.label}. {best.reason}</span>
        ) : (
          <span className="block">{WORDS.none}. <button type="button" className="underline" onClick={() => setEditing("new")}>{WORDS.addModel}</button></span>
        ))}
        {warn.map((w) => <span key={w} role="status" className="block font-medium text-ink-2">Check: {w}</span>)}
      </span>
    );
  };
  const fromSaved = { default_model: current, writer_model: writer, extract_model: reader, draft_model: drafter, screening_model: data.screening_model, planning_model: data.planning_model, brief_model: data.brief_model };
  /** One step: what it does, the model chosen now (the select), what was saved if changed, and the advice. */
  const slotRow = (slot: SlotKey, label: string, does: string, blank: string, onPick?: (v: string) => void) => {
    const k = KEY[slot];
    const changed = picks[slot] !== saved[slot];
    const nameOf = (c: string) => models.find((m) => m.code === c)?.label ?? (c || blank);
    return (
      <div key={slot} className={`grid gap-2 p-3 md:grid-cols-[minmax(0,15rem)_minmax(0,1fr)] md:gap-4 ${changed ? "bg-surface-2" : ""}`}>
        <div>
          <div className="text-body font-medium text-ink">{label}</div>
          {does && <div className="text-label text-muted">{does}</div>}
        </div>
        <div>
          <Select aria-label={label} value={chosen[k]} disabled={slot !== "default" && !chosen.default_model} onChange={(e) => (onPick ? onPick(e.target.value) : setChosen({ ...chosen, [k]: e.target.value }))}>
            {options(blank, slot === "default" || slot === "writer" || slot === "extract" ? undefined : slot)}
          </Select>
          {changed && <div className="mt-1 text-label text-muted">Changed from: {nameOf(saved[slot])}</div>}
          {advice(slot)}
        </div>
      </div>
    );
  };
  return (
    <div className="space-y-4">
      {!current && <Notice title="No default chosen">The environment&rsquo;s settings are used ({fallback}). Add a model and make it the default to manage it here.</Notice>}
      <Section title="Which model does what" subtitle="Writing and research must use the same provider and address as the default. Choosing a new default clears the others.">
        <div className="divide-y divide-line rounded-md border border-line">
          {slotRow("default", "Default model", "Every step not set below", "Environment settings", (e) => setChosen({ default_model: e, writer_model: "", extract_model: "", draft_model: "", screening_model: "", planning_model: "", brief_model: "" }))}
          {slotRow("writer", "Writing model", "Emails, notes, profiles, public pages", "Same as the default")}
          {slotRow("extract", "Research model", "Reads sites, news and people", "Same as the default")}
        </div>
        {([
          [WORDS.onboardingHeading, WORDS.onboardingNote, ["draft", "brief"]],
          [WORDS.heading, WORDS.headingNote, ["screening", "planning"]],
        ] as [string, string, SlotKey[]][]).map(([heading, note, slots]) => (
          <div key={heading}>
            <h3 className="mt-5 text-body font-semibold text-ink">{heading}</h3>
            <p className="mb-3 text-small text-muted">{note}</p>
            <div className="divide-y divide-line rounded-md border border-line">
              {slots.map((slot) => slotRow(slot, SLOTS[slot].label, "", "Same as the default"))}
            </div>
          </div>
        ))}
        <div className={`mt-4 flex flex-wrap items-center gap-3 rounded-md border px-3 py-2 ${dirty ? "border-primary bg-surface-2" : "border-transparent"}`}>
          {dirty && <span role="status" className="text-small font-medium text-ink">Unsaved changes</span>}
          <Button variant="primary" busy={choose.isPending} disabled={!dirty} onClick={() => choose.mutate()}>Save choices</Button>
          {dirty && <Button variant="secondary" disabled={choose.isPending} onClick={() => setChosen(fromSaved)}>Discard</Button>}
          <Saved show={choose.isSuccess && !dirty}>Saved. Used from the next call.</Saved>
        </div>
        <Problem error={choose.error} className="mt-2" />
      </Section>
      <Section
        title="Models"
        actions={
          <>
            {models.length === 0 && <Button variant="secondary" onClick={() => setEditing("current")}>Add the current model</Button>}
            <Button variant="secondary" onClick={() => setEditing("new")}><Plus className="size-4" aria-hidden /> Add a model</Button>
          </>
        }
      >
        {models.length === 0 ? (
          <p className="text-body text-muted">No model added yet.</p>
        ) : (
          <Table>
            <thead>
              <tr>
                <Th>Model</Th>
                <Th>Provider and address</Th>
                <Th>Key</Th>
                <Th><span className="sr-only">Actions</span></Th>
              </tr>
            </thead>
            <tbody>
              {models.map((m) => {
                const used = usedBy(m.code, saved);
                const inUse = used.length > 0;
                return (
                  <tr key={m.code} className="align-top">
                    <Td>
                      <div className="flex flex-wrap items-center gap-1.5 font-medium">
                        {m.label}
                        {m.code === current && <Pill tone="good">Default</Pill>}
                        {m.code === writer && <Pill tone="muted">Writing</Pill>}
                        {m.code === reader && <Pill tone="muted">Research</Pill>}
                        {used.filter((u) => !["Default model", "Writing model", "Research model"].includes(u)).map((u) => <Pill key={u} tone="muted">{u.replace(" model", "")}</Pill>)}
                      </div>
                      <div className="font-mono text-label text-muted">{m.model}</div>
                      <div className="text-label text-muted">{m.temperature == null ? "no temperature" : `temperature ${m.temperature}`}</div>
                      <div className="mt-1 flex flex-wrap gap-1.5 text-label" data-chips={m.code}>
                        {[
                          m.input_credits || m.output_credits ? `${m.input_credits} in · ${m.output_credits} out per million` : "price not set",
                          m.reasoning_effort ? `reasoning ${m.reasoning_effort}` : "no reasoning effort",
                          `max ${m.max_tokens.toLocaleString()} tokens`,
                          used.length ? `used for: ${used.join(", ")}` : "not used",
                        ].map((c) => <span key={c} className="rounded-full border border-line bg-surface-2 px-2 py-0.5 text-muted">{c}</span>)}
                      </div>
                      {tested[m.code] && (
                        <div role="status" className={`mt-1 text-label ${tested[m.code]!.ok ? "text-good" : "text-error"}`}>{tested[m.code]!.message}</div>
                      )}
                    </Td>
                    <Td className="text-small">
                      {m.provider.replaceAll("_", " ")}
                      <div className="max-w-56 truncate font-mono text-label text-muted" title={m.base_url}>{m.base_url || "the provider's own address"}</div>
                    </Td>
                    <Td className="text-small">{m.key ? <span className="font-mono">{m.key}</span> : <span className="text-muted">Shared key</span>}</Td>
                    <Td className="text-right whitespace-nowrap">
                      <Button variant="tertiary" size="sm" busy={test.isPending && test.variables === m.code} onClick={() => test.mutate(m.code)} title="One tiny real call to the model">Test</Button>
                      <Button variant="tertiary" size="sm" onClick={() => setEditing(m)}>Edit</Button>
                      <Button variant="tertiary" size="sm" title="A new model with these settings and key; change what differs" onClick={() => setEditing({ copyOf: m })}>Copy</Button>
                      <Button variant="tertiary" size="sm" disabled={inUse} title={inUse ? "In use: choose another first" : undefined} onClick={() => setRemoving(m)}>
                        <span className={inUse ? undefined : "text-error"}>Remove</span>
                      </Button>
                      {inUse && <div className="text-label text-muted">In use: choose another first</div>}
                    </Td>
                  </tr>
                );
              })}
            </tbody>
          </Table>
        )}
        <Problem error={test.error} className="mt-3" />
      </Section>
      <Fallback data={data} onSaved={save} active={!current} />
      {editing && (
        <ModelDialog
          model={typeof editing === "object" && !("copyOf" in editing) ? editing : null}
          copyOf={typeof editing === "object" && "copyOf" in editing ? editing.copyOf : undefined}
          start={editing === "current" ? fromCurrent(data) : undefined}
          providers={data.providers}
          taken={models.map((m) => m.code)}
          onClose={() => setEditing(null)}
          onDone={(saved) => {
            save(saved);
            setEditing(null);
          }}
        />
      )}
      <ConfirmDialog open={Boolean(removing)} title={`Remove ${removing?.label ?? ""}?`} confirmLabel="Remove" danger busy={remove.isPending} onCancel={() => setRemoving(null)} onConfirm={() => removing && remove.mutate(removing.code)}>
        Its settings and its own key are deleted. Nothing uses it now.
        <Problem error={remove.error} className="mt-2" />
      </ConfirmDialog>
    </div>
  );
}

/** A starting point taken from the settings in use, so the current model is one click away. */
function fromCurrent(data: Listing): Partial<Model> {
  const llm = data.llm;
  const model = String(llm.llm_model ?? "");
  const charge = data.llm_charges.find((c) => c.model === model);
  return {
    code: model.split("/").pop()?.toLowerCase().replace(/[^a-z0-9._-]/g, "-") ?? "",
    label: model,
    provider: String(llm.llm_provider ?? "openai_compatible"),
    model,
    base_url: String(llm.llm_base_url ?? ""),
    temperature: Number(llm.llm_temperature ?? 0.7),
    max_tokens: Number(llm.llm_max_tokens ?? 4000),
    input_credits: charge?.per_million_input ?? 0,
    output_credits: charge?.per_million_output ?? 0,
  };
}

/** The first free code for a copy: `code-copy`, then `code-copy-2` and on. */
function copyCode(code: string, taken: string[]): string {
  for (let n = 1; ; n++) {
    const next = n === 1 ? `${code}-copy` : `${code}-copy-${n}`;
    if (!taken.includes(next)) return next;
  }
}

function ModelDialog({ model, copyOf, start, providers, taken, onClose, onDone }: { model: Model | null; copyOf?: Model; start?: Partial<Model>; providers: Schemas["LlmProviderOut"][]; taken: string[]; onClose: () => void; onDone: (data: unknown) => void }) {
  const from = model ?? copyOf ?? start ?? {};
  const [code, setCode] = useState(copyOf ? copyCode(copyOf.code, taken) : (from.code ?? ""));
  const [label, setLabel] = useState(copyOf ? `${copyOf.label} (copy)` : (from.label ?? ""));
  const [provider, setProvider] = useState(from.provider ?? "openai_compatible");
  const [name, setName] = useState(from.model ?? "");
  const [baseUrl, setBaseUrl] = useState(from.base_url ?? "");
  const [key, setKey] = useState("");
  const [removeKey, setRemoveKey] = useState(false);
  const [asking, setAsking] = useState(false);
  const [temperature, setTemperature] = useState(from.temperature == null ? "" : String(from.temperature));
  const [maxTokens, setMaxTokens] = useState(String(from.max_tokens ?? 4000));
  const [effort, setEffort] = useState(from.reasoning_effort ?? "");
  const [input, setInput] = useState(String(from.input_credits ?? ""));
  const [output, setOutput] = useState(String(from.output_credits ?? ""));
  const preset = providers.find((p) => p.code === provider);
  // Only the settings this provider type takes: reasoning effort goes only to OpenAI-style APIs,
  // and Gemini's and Copilot's addresses are fixed.
  const takesEffort = provider === "openai" || provider === "openai_compatible";
  const takesBaseUrl = provider !== "gemini" && provider !== "github_copilot";
  const clash = !model && taken.includes(code.trim());
  // A copy uses the original's saved key (read on the server) while the provider and address stay
  // the same and no other key is typed; another host never gets it.
  const sentBaseUrl = takesBaseUrl ? baseUrl.trim() : "";
  const sameHost = Boolean(copyOf) && provider === copyOf?.provider && sentBaseUrl === copyOf?.base_url;
  const reuseKey = Boolean(copyOf?.key) && sameHost && !key.trim();
  const ready = code.trim() && label.trim() && name.trim() && !clash && (!preset?.needs_base_url || baseUrl.trim());
  const save = useMutation({
    mutationFn: () => {
      const body: ModelIn = {
        label: label.trim(),
        provider: provider as ModelIn["provider"],
        model: name.trim(),
        base_url: takesBaseUrl ? baseUrl.trim() : "",
        temperature: temperature.trim() === "" ? null : Number(temperature),
        max_tokens: Math.round(Number(maxTokens)),
        reasoning_effort: (takesEffort ? effort : "") as ModelIn["reasoning_effort"],
        input_credits: Number(input || 0),
        output_credits: Number(output || 0),
        api_key: removeKey ? "" : key.trim() ? key.trim() : null,
        key_from: reuseKey ? copyOf?.code : null,
      };
      return ok(client.PUT("/api/admin/models/{code}", { params: { path: { code: code.trim() } }, body }));
    },
    onSuccess: onDone,
  });
  // A refusal that names one of the fields is shown next to it (the server names it by label).
  const refused = save.error instanceof ApiProblem ? save.error.message : "";
  const fieldError = (label: string) => (refused.includes(label) ? refused : null);
  const named = ["Temperature", "Max tokens", "Reasoning effort"].some((l) => refused.includes(l));
  return (
    <>
      <Dialog
        title={model ? `Edit ${model.label}` : copyOf ? `Copy ${copyOf.label}` : "Add a model"}
        onClose={onClose}
        footer={
          <>
            <Button variant="secondary" onClick={onClose}>Cancel</Button>
            <Button variant="primary" busy={save.isPending} disabled={!ready} onClick={() => (removeKey ? setAsking(true) : save.mutate())}>Save model</Button>
          </>
        }
      >
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Name shown here">{(p) => <Input {...p} value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Example model on a host" />}</Field>
          <Field label="Code" hint={model ? "Fixed." : clash ? "Already used." : "Letters, digits, . - _"}>{(p) => <Input {...p} value={code} disabled={Boolean(model)} onChange={(e) => setCode(e.target.value)} placeholder="example-model" className="font-mono" />}</Field>
        </div>
        <Field label="Provider type" hint="How the engine talks to it. Most hosted open models use the OpenAI-compatible type with the host's base URL.">
          {(p) => (
            <Select
              {...p}
              value={provider}
              onChange={(e) => {
                // Another provider's address would send this provider's key to the wrong host.
                setProvider(e.target.value);
                setBaseUrl("");
              }}
            >
              {providers.map((pr) => (
                <option key={pr.code} value={pr.code}>{PROVIDER_LABEL[pr.code] ?? pr.code}</option>
              ))}
            </Select>
          )}
        </Field>
        <Field label="Model name at the provider" hint={copyOf ? "Change this to the other model; everything else is copied." : "Exactly as the provider spells it."}>{(p) => <Input {...p} value={name} autoFocus={Boolean(copyOf)} onFocus={(e) => copyOf && e.currentTarget.select()} onChange={(e) => setName(e.target.value)} className="font-mono" />}</Field>
        {takesBaseUrl && <Field label={preset?.needs_base_url ? "Base URL (required)" : "Base URL"} hint={preset?.needs_base_url ? "The OpenAI-compatible endpoint, ending before /chat/completions." : `Empty: ${preset?.default_base_url || "the provider's own address"}. Set it only for a proxy.`}>
          {(p) => <Input {...p} name="model-base-url" autoComplete="off" data-1p-ignore data-lpignore="true" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder={preset?.default_base_url || ""} className="font-mono" />}
        </Field>}
        <Field label="API key" hint={preset?.needs_key === false ? "This provider needs no key." : reuseKey ? `Uses the saved key of ${copyOf?.label} (${copyOf?.key}). Type a key only to use a different one.` : copyOf?.key && !sameHost && !key.trim() ? "Another provider or address: the original's key is not sent there. Type this model's key." : model?.key ? "A key is saved and never shown. Leave empty to keep it, or type a new one to replace it." : "Stored encrypted and never shown again. Empty: the shared language model key, which works only for a model of the environment's provider."}>
          {(p) => <Input {...p} name="model-api-key" type="password" autoComplete="new-password" data-1p-ignore data-lpignore="true" value={key} disabled={removeKey} onChange={(e) => setKey(e.target.value)} className="font-mono" />}
        </Field>
        {model?.key && (
          <label className="flex min-h-6 items-center gap-2 text-small">
            <input type="checkbox" checked={removeKey} onChange={(e) => setRemoveKey(e.target.checked)} className="size-4 accent-[var(--primary)]" />
            Remove its own key (use the shared key)
          </label>
        )}
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Temperature" error={fieldError("Temperature")} hint="0 to 2; leave empty if the model does not take one">{(p) => <Input {...p} type="number" min={0} max={2} step="0.1" value={temperature} onChange={(e) => setTemperature(e.target.value)} />}</Field>
          <Field label="Max tokens" error={fieldError("Max tokens")} hint="Reasoning models need room">{(p) => <Input {...p} type="number" min={16} max={200000} step="500" value={maxTokens} onChange={(e) => setMaxTokens(e.target.value)} />}</Field>
          {takesEffort && <Field label="Reasoning effort" error={fieldError("Reasoning effort")} hint="Only for models that think">
            {(p) => (
              <Select {...p} value={effort} onChange={(e) => setEffort(e.target.value)}>
                <option value="">None</option>
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
              </Select>
            )}
          </Field>}
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Credits per million input tokens" hint="What it reads">{(p) => <Input {...p} type="number" min={0} step="1" value={input} onChange={(e) => setInput(e.target.value)} />}</Field>
          <Field label="Credits per million output tokens" hint="What it writes">{(p) => <Input {...p} type="number" min={0} step="1" value={output} onChange={(e) => setOutput(e.target.value)} />}</Field>
        </div>
        <p className="text-small text-muted">Kept for reference: customers pay per record, so model calls use no AI credits.</p>
        {!named && <Problem error={save.error} />}
      </Dialog>
      <ConfirmDialog open={asking} title="Remove this model's own key?" confirmLabel="Remove the key" danger busy={save.isPending} onCancel={() => setAsking(false)} onConfirm={() => save.mutate()}>
        The model falls back to the shared language model key. The saved key is deleted.
      </ConfirmDialog>
    </>
  );
}

const LLM_LABELS: [string, string][] = [
  ["llm_provider", "Provider"],
  ["llm_base_url", "Base URL"],
  ["llm_model", "Model"],
  ["llm_copy_model", "Writing model (blank: same)"],
  ["llm_extract_model", "Research model (blank: same)"],
  ["llm_temperature", "Temperature"],
  ["llm_max_tokens", "Max tokens"],
];
type ChargeRow = { model: string; input: string; output: string };

function chargeRows(llm: Record<string, string | number>, charges: Charge[]): ChargeRow[] {
  const inUse = [llm.llm_model, llm.llm_copy_model, llm.llm_extract_model].map((v) => String(v ?? "")).filter(Boolean);
  return [...new Set([...inUse, ...charges.map((c) => c.model)])].map((model) => {
    const found = charges.find((c) => c.model === model);
    return { model, input: found ? String(found.per_million_input) : "", output: found ? String(found.per_million_output) : "" };
  });
}

/** The environment's own settings and charges for models not in the list: closed, because it is the fallback. */
function Fallback({ data, onSaved, active }: { data: Listing; onSaved: (data: unknown) => void; active: boolean }) {
  const [form, setForm] = useState<Record<string, string>>(Object.fromEntries(Object.entries(data.llm).map(([k, v]) => [k, String(v)])));
  const [rows, setRows] = useState<ChargeRow[]>(() => chargeRows(data.llm, data.llm_charges));
  const setRow = (i: number, change: Partial<ChargeRow>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...change } : r)));
  const priced = rows.filter((r) => r.model.trim() && r.input.trim() !== "" && r.output.trim() !== "");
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
    <Section fold title="Environment settings and other charges" subtitle={active ? "In use now: no default model is chosen, so these settings run every call." : "Not in use now: a default model is chosen. Applies only if none is chosen."}>
      <div className="grid gap-3 sm:grid-cols-2">
        {LLM_LABELS.map(([name, label]) => (
          <Field key={name} label={label}>{(p) => <Input {...p} value={form[name] ?? ""} onChange={(e) => setForm({ ...form, [name]: e.target.value })} />}</Field>
        ))}
      </div>
      <h3 className="mt-5 text-body font-semibold text-ink">Each model&rsquo;s charge, in credits per million tokens</h3>
      <div className="mt-2 space-y-2">
        {rows.map((r, i) => (
          <div key={i} className="flex flex-wrap items-end gap-2">
            <Field label="Model" className="min-w-48 flex-1">{(p) => <Input {...p} value={r.model} onChange={(e) => setRow(i, { model: e.target.value })} className="font-mono" />}</Field>
            <Field label="Input">{(p) => <Input {...p} type="number" min={0} value={r.input} onChange={(e) => setRow(i, { input: e.target.value })} className="w-28" />}</Field>
            <Field label="Output">{(p) => <Input {...p} type="number" min={0} value={r.output} onChange={(e) => setRow(i, { output: e.target.value })} className="w-28" />}</Field>
            <Button variant="tertiary" size="sm" onClick={() => setRows(rows.filter((_, j) => j !== i))} aria-label={`Remove the row for ${r.model || "this model"}`}>Remove row</Button>
          </div>
        ))}
        <Button variant="secondary" size="sm" onClick={() => setRows([...rows, { model: "", input: "", output: "" }])}>Add a row</Button>
      </div>
      <div className="mt-4 flex items-center gap-3">
        <Button variant="primary" busy={save.isPending} onClick={() => save.mutate()}>Save</Button>
        <Saved show={save.isSuccess}>Saved. The worker uses it on its next run.</Saved>
      </div>
      <Problem error={save.error} className="mt-3" />
    </Section>
  );
}
