import { Lock, X } from "lucide-react";
import { A } from "../../mode/dictionary";
import { useEffect, useId, useRef, useState } from "react";
import { ApiProblem, client, ok, type Schemas } from "../../api/client";
import { useMode } from "../../mode/ModeContext";
import { Button } from "../../ui/core";
import { Field, Input, Segmented, Select } from "../../ui/form";
import { useToast } from "../../ui/overlay";
import { problemText } from "./act";
import { useRefreshAll, type Company } from "./data";
import { BAND_LABEL, BAND_VALUE, bandOf, countryOptions, type Band } from "./fields";

type Campaign = Schemas["CampaignOut"];
type Patch = Schemas["CompanyPatch"];

const BANDS: readonly { value: Band; label: string }[] = (["low", "normal", "high"] as const).map((b) => ({ value: b, label: BAND_LABEL[b] }));

/**
 * Edit a record's own fields in a drawer on the right: name, country, priority and campaign. The
 * website is fixed. What you set here wins: the engine never changes it again (`manual_fields`).
 */
export function EditDrawer({ open, onClose, company, campaigns, engineCountry }: { open: boolean; onClose: () => void; company: Company; campaigns: Campaign[]; engineCountry: string | null }) {
  const { words } = useMode();
  const record = words.record.toLowerCase();
  const toast = useToast();
  const refresh = useRefreshAll();
  const ref = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  const [name, setName] = useState("");
  const [country, setCountry] = useState("");
  const [band, setBand] = useState<Band>("normal");
  const [campaign, setCampaign] = useState("");
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      setName(company.name ?? "");
      setCountry(company.country_code ?? "");
      setBand(bandOf(company.priority));
      setCampaign(company.campaign_id ?? "");
      setProblem(null);
      dialog.showModal();
    }
    if (!open && dialog.open) dialog.close();
    // Only when it opens: the form keeps what the person typed while it is open.
  }, [open]);

  const changes: Omit<Patch, "row_version"> = {};
  if (name.trim() && name.trim() !== (company.name ?? "")) changes.name = name.trim();
  if (country && country !== (company.country_code ?? "")) changes.country_code = country;
  if (band !== bandOf(company.priority)) changes.priority = BAND_VALUE[band];
  if (campaign && campaign !== (company.campaign_id ?? "")) changes.campaign_id = campaign;
  const dirty = Object.keys(changes).length > 0;

  const save = async () => {
    if (!dirty) return onClose();
    setSaving(true);
    setProblem(null);
    try {
      await ok(client.PATCH("/api/companies/{company_id}", { params: { path: { company_id: company.id } }, body: { ...changes, row_version: company.row_version } }));
      refresh();
      toast({ message: "Changes saved. The engine keeps your values." });
      onClose();
    } catch (e) {
      setProblem(e instanceof ApiProblem && e.status === 409 ? `Someone changed this ${record} meanwhile. Your edits are kept; reload to see theirs.` : problemText(e, "That didn't save. Your edits are kept; try again."));
    } finally {
      setSaving(false);
    }
  };

  const engineDiffers = engineCountry && engineCountry.toUpperCase() !== (country || "").toUpperCase();
  const engineName = engineCountry ? countryOptions(engineCountry).find((c) => c.code === engineCountry.toUpperCase())?.name ?? engineCountry : "";

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        if (!saving) onClose();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget && !saving) onClose();
      }}
      className="m-0 ml-auto h-dvh max-h-none w-full max-w-[30rem] border-l border-line bg-surface p-0 text-ink shadow-3 backdrop:bg-scrim"
    >
      <div className="flex h-full flex-col">
        <header className="flex items-center justify-between gap-3 border-b border-line px-6 py-4">
          <h2 id={titleId} className="text-title font-semibold">
            Edit {record}
          </h2>
          <Button variant="tertiary" size="sm" aria-label="Close" onClick={onClose} disabled={saving}>
            <X className="size-5" aria-hidden />
          </Button>
        </header>
        <form
          id={`${titleId}-form`}
          className="flex-1 space-y-5 overflow-y-auto px-6 py-5"
          onSubmit={(e) => {
            e.preventDefault();
            void save();
          }}
        >
          <Field label="Name">{(p) => <Input {...p} value={name} onChange={(e) => setName(e.target.value)} autoFocus />}</Field>
          <Field label="Website" hint={`Set when the ${record} was added.`}>
            {(p) => (
              <div className="relative">
                <Input {...p} value={company.domain} readOnly aria-readonly className="bg-surface-2 pr-10 text-ink-2" />
                <Lock className="pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2 text-muted" aria-hidden />
              </div>
            )}
          </Field>
          <Field label="Country" hint={engineDiffers ? `The engine found ${engineName}. Your choice is kept and the engine won't change it.` : undefined}>
            {(p) => (
              <Select {...p} value={country} onChange={(e) => setCountry(e.target.value)}>
                {!country && <option value="">Not known</option>}
                {countryOptions(company.country_code).map((c) => (
                  <option key={c.code} value={c.code}>
                    {c.name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <div>
            <div className="mb-1 text-small font-semibold text-ink-2">Priority</div>
            <Segmented label="Priority" value={band} onChange={setBand} options={BANDS} />
          </div>
          <Field label="Campaign" hint={`${A(words.message.toLowerCase())} already written stays as it is; later steps use the new campaign.`}>
            {(p) => (
              <Select {...p} value={campaign} onChange={(e) => setCampaign(e.target.value)}>
                {!campaign && <option value="">None</option>}
                {campaigns
                  .filter((c) => c.status !== "archived" || c.id === company.campaign_id)
                  .map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                      {c.status && c.status !== "active" ? ` (${c.status})` : ""}
                    </option>
                  ))}
              </Select>
            )}
          </Field>
          {problem && (
            <p role="alert" className="rounded-lg border border-error/30 bg-error-soft px-3 py-2 text-small text-error">
              {problem}
            </p>
          )}
        </form>
        <footer className="sticky bottom-0 flex justify-end gap-2 border-t border-line bg-surface px-6 py-4">
          <Button variant="tertiary" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form={`${titleId}-form`} busy={saving}>
            Save changes
          </Button>
        </footer>
      </div>
    </dialog>
  );
}
