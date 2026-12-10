import { useEffect, useRef, useState } from "react";
import { client, ok } from "../../api/client";
import { useMode } from "../../mode/ModeContext";
import { Button } from "../../ui/core";
import { Field, Input, Select } from "../../ui/form";
import type { Row } from "../records/data";
import { useAct, useHeldAt, type PolicyStage } from "./act";

/** The server's `PolicyStage` values in pipeline order, in plain words. */
const STAGES: [PolicyStage, string][] = [
  ["gate", "Fit check"],
  ["contacts", "Contacts"],
  ["email", "Email"],
  ["copy", "Writing"],
  ["deliver", "Saving to the mailbox"],
];

/** Skip the country rule for one record, from a step onward. Only shown with `compliance.write`. */
export function SkipRule({ company, onClose }: { company: Row; onClose: () => void }) {
  const { mode } = useMode();
  const heldAt = useHeldAt(company, true);
  const [picked, setPicked] = useState<PolicyStage | null>(null);
  const [why, setWhy] = useState("");
  const from = picked ?? heldAt ?? "gate";
  // The server refuses a skip that starts after the step that held it.
  const latest = heldAt ? STAGES.findIndex(([s]) => s === heldAt) : STAGES.length - 1;
  const act = useAct();
  const box = useRef<HTMLFormElement>(null);
  useEffect(() => box.current?.querySelector("select")?.focus(), []);
  return (
    <form
      ref={box}
      aria-label="Skip the country rule"
      className="card mt-4 ml-auto grid w-full gap-3 p-4 shadow-2 sm:max-w-md"
      onKeyDown={(e) => e.key === "Escape" && onClose()}
      onSubmit={(e) => {
        e.preventDefault();
        if (!why.trim()) return;
        act.mutate(
          {
            run: () => ok(client.POST("/api/companies/{company_id}/policy-skip", { params: { path: { company_id: company.id } }, body: { from_stage: from, reason: why.trim() } })),
            done: "Country rule skipped for this one.",
          },
          { onSuccess: onClose },
        );
      }}
    >
      <div className="text-body font-semibold text-ink">Skip the country rule</div>
      <Field label="From step">
        {(p) => (
          <Select {...p} value={from} onChange={(e) => setPicked(e.target.value as PolicyStage)}>
            {STAGES.map(([value, label], i) => (
              <option key={value} value={value} disabled={i > latest}>
                {value === "email" && mode === "job" ? "Address" : label}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <Field label="Why (required)">{(p) => <Input {...p} required maxLength={1000} value={why} onChange={(e) => setWhy(e.target.value)} />}</Field>
      <div className="flex justify-end gap-2">
        <Button variant="tertiary" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" busy={act.isPending} disabled={!why.trim()} disabledReason="Say why first.">
          Skip the rule
        </Button>
      </div>
      <p className="border-t border-line pt-3 text-small text-muted">Only people who manage policies can do this. It is recorded.</p>
    </form>
  );
}
