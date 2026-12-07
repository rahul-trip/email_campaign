/** Add or edit one country's rule, in a dialog over the Policies page (screen 94). Admins only. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { client, ok } from "../../api/client";
import { useCurrent } from "../../app/session";
import { a } from "../../mode/dictionary";
import { useMode } from "../../mode/ModeContext";
import { Button } from "../../ui/core";
import { Field, Input, Segmented, Select, Textarea } from "../../ui/form";
import { ConfirmDialog, useToast } from "../../ui/overlay";
import { countryOptions } from "../records/fields";
import { Problem } from "../settings/parts";
import { missingText, PLACEHOLDERS, previewFooter, RULES, SOURCES, ruleCountry, type Policy, type Provenance, type Rule } from "./policy";

const ALL = SOURCES.map((s) => s.value);

export function PolicyDialog({ open, policy, taken, onClose }: { open: boolean; policy: Policy | null; taken: string[]; onClose: () => void }) {
  const jobSeeker = useCurrent().workspace.kind === "job_seeker";
  const { words } = useMode();
  const record = words.record.toLowerCase();
  const toast = useToast();
  const queryClient = useQueryClient();
  const ref = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  const [code, setCode] = useState("");
  const [rule, setRule] = useState<Rule>("allow_with_footer");
  const [corporate, setCorporate] = useState(false);
  const [sources, setSources] = useState<Provenance[]>(ALL);
  const [footer, setFooter] = useState("");
  const [reviewer, setReviewer] = useState("");
  const [tried, setTried] = useState(false);
  const [removing, setRemoving] = useState(false);
  const sender = useQuery({ queryKey: ["sender"], queryFn: () => ok(client.GET("/api/settings/sender-profile")), enabled: open });

  const save = useMutation({
    mutationFn: () =>
      ok(
        client.PUT("/api/settings/policies/{country_code}", {
          params: { path: { country_code: code } },
          body: {
            rule,
            requires_corporate_subscriber: corporate,
            // Every source ticked is the server's "any source" (null), as a new rule starts.
            allowed_provenance: sources.length === ALL.length ? null : ALL.filter((s) => sources.includes(s)),
            footer_template: footer.trim() || null,
            reviewed_by: reviewer.trim() || null,
          },
        }),
      ),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: ["policies"] });
      toast({ message: `${ruleCountry(saved.country_code)} saved${policy && saved.version !== policy.version ? ` as version ${saved.version}` : ""}.` });
      onClose();
    },
  });
  const remove = useMutation({
    mutationFn: () => ok(client.DELETE("/api/settings/policies/{country_code}", { params: { path: { country_code: code } } })),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["policies"] });
      toast({ message: `${ruleCountry(code)} removed.` });
      setRemoving(false);
      onClose();
    },
  });

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      setCode(policy?.country_code ?? "");
      setRule(policy?.rule ?? "allow_with_footer");
      setCorporate(policy?.requires_corporate_subscriber ?? false);
      setSources(policy?.allowed_provenance ?? ALL);
      setFooter(policy?.footer_template ?? "");
      setReviewer(policy?.reviewed_by ?? "");
      setTried(false);
      save.reset();
      remove.reset();
      dialog.showModal();
    }
    if (!open && dialog.open) dialog.close();
    // Only when it opens: the form keeps what the person typed while it is open.
  }, [open]);

  const busy = save.isPending || remove.isPending;
  const codeError = tried && !code ? "Pick a country." : null;
  const footerError = tried && rule === "allow_with_footer" && !footer.trim() ? "Write the footer this rule adds." : null;
  const preview = footer.trim() && sender.data ? previewFooter(footer.trim(), sender.data as Record<string, unknown>, jobSeeker) : null;
  const toggle = (s: Provenance) => setSources((now) => (now.includes(s) ? now.filter((x) => x !== s) : [...now, s]));
  const submit = () => {
    setTried(true);
    if (!code || (rule === "allow_with_footer" && !footer.trim())) return;
    save.mutate();
  };
  const options = countryOptions(policy?.country_code === "ZZ" ? null : policy?.country_code).filter((c) => c.code === policy?.country_code || !taken.includes(c.code));

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) onClose();
      }}
      className="m-auto max-h-[calc(100dvh-2rem)] w-[min(44rem,calc(100vw-2rem))] rounded-card border border-line bg-surface p-0 text-ink shadow-3 backdrop:bg-scrim"
    >
      <div className="flex max-h-[calc(100dvh-2rem)] flex-col">
        <header className="flex items-center justify-between gap-3 border-b border-line px-6 py-4">
          <h2 id={titleId} className="text-title font-semibold">
            {policy ? `Edit ${ruleCountry(policy.country_code)}` : "Add a country"}
          </h2>
          <Button variant="tertiary" size="sm" aria-label="Close" onClick={onClose} disabled={busy}>
            <X className="size-5" aria-hidden />
          </Button>
        </header>
        <form
          id={`${titleId}-form`}
          className="flex-1 space-y-5 overflow-y-auto px-6 py-5"
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <Field label="Country" error={codeError}>
            {(p) => (
              <Select {...p} value={code} disabled={!!policy} onChange={(e) => setCode(e.target.value)}>
                {!code && <option value="">Choose a country</option>}
                {policy?.country_code === "ZZ" && <option value="ZZ">{ruleCountry("ZZ")}</option>}
                {options.map((c) => (
                  <option key={c.code} value={c.code}>
                    {c.name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <div>
            <div className="mb-1 text-small font-semibold text-ink-2">Rule</div>
            <Segmented label="Rule" value={rule} onChange={setRule} options={RULES} />
          </div>
          <label className="flex items-start gap-3">
            <input type="checkbox" checked={corporate} onChange={(e) => setCorporate(e.target.checked)} className="mt-1 size-4 accent-primary" />
            <span>
              <span className="block text-body font-semibold text-ink">Only companies, not sole traders</span>
              <span className="block text-small text-muted">Holds {a(record)} when we cannot tell it is a company.</span>
            </span>
          </label>
          <fieldset>
            <legend className="mb-2 text-small font-semibold text-ink-2">Where addresses may come from</legend>
            <div className="grid gap-x-6 gap-y-2 sm:grid-cols-2">
              {SOURCES.map((s) => (
                <label key={s.value} className="flex min-h-8 items-center gap-3 text-body text-ink">
                  <input type="checkbox" checked={sources.includes(s.value)} onChange={() => toggle(s.value)} className="size-4 accent-primary" />
                  {s.label}
                </label>
              ))}
            </div>
            {sources.length === 0 && <p className="mt-1 text-small text-attention">No source ticked: every address here needs consent.</p>}
          </fieldset>
          <Field label="Footer" error={footerError} hint={`Fields: ${PLACEHOLDERS.map((p) => `{${p}}`).join(", ")}.`}>
            {(p) => <Textarea {...p} rows={3} value={footer} onChange={(e) => setFooter(e.target.value)} className="font-mono text-small" placeholder={rule === "block" ? "Not used while blocked" : "{sender_legal_name}, {postal_address}."} />}
          </Field>
          {footer.trim() && (
            <div className="rounded-xl border border-line bg-surface-2 px-4 py-3">
              <div className="text-small font-semibold text-ink-2">Preview</div>
              {sender.isError ? (
                <p className="mt-1 text-small text-muted">The sender profile could not be read.</p>
              ) : !preview ? (
                <p className="mt-1 text-small text-muted">Reading the sender profile…</p>
              ) : preview.missing.length > 0 ? (
                <p className="mt-1 text-small text-attention">
                  The server refuses this footer: “{missingText(preview.missing)}”. {words.messages} to this country stop until the sender profile fills it.
                </p>
              ) : (
                <p className="mt-1 text-body whitespace-pre-line text-ink">{preview.text}</p>
              )}
            </div>
          )}
          <Field label="Reviewed by" hint={policy?.reviewed_by ? "Left blank, the last name stays." : undefined}>
            {(p) => <Input {...p} value={reviewer} onChange={(e) => setReviewer(e.target.value)} placeholder="Who checked this?" />}
          </Field>
          {policy && (
            <Field label="Version" hint={`A change to the rule, sources or footer makes it version ${policy.version + 1}.`}>
              {(p) => <Input {...p} value={String(policy.version)} readOnly aria-readonly className="bg-surface-2 text-ink-2" />}
            </Field>
          )}
          <Problem error={save.error} />
        </form>
        <footer className="flex flex-wrap items-center gap-2 border-t border-line px-6 py-4">
          {policy && (
            <Button variant="danger" onClick={() => setRemoving(true)} disabled={busy}>
              Remove
            </Button>
          )}
          <div className="ml-auto flex gap-2">
            <Button variant="tertiary" onClick={onClose} disabled={busy}>
              Cancel
            </Button>
            <Button type="submit" form={`${titleId}-form`} variant="primary" busy={save.isPending}>
              Save country
            </Button>
          </div>
        </footer>
      </div>
      <ConfirmDialog open={removing} danger title={`Remove the rule for ${ruleCountry(code)}?`} confirmLabel="Remove rule" busy={remove.isPending} onCancel={() => setRemoving(false)} onConfirm={() => remove.mutate()}>
        {words.records} in {ruleCountry(code)} are held at their next step until a rule is added again. The change is recorded.
        <Problem error={remove.error} className="mt-3" />
      </ConfirmDialog>
    </dialog>
  );
}
