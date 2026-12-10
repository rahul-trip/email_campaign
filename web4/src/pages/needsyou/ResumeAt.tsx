import { useState } from "react";
import type { Schemas } from "../../api/client";
import { useMode } from "../../mode/ModeContext";
import { Button } from "../../ui/core";
import { Segmented } from "../../ui/form";
import type { Row } from "../records/data";
import { releaseHold, useAct, useHeldAt, type PolicyStage } from "./act";

type Step = "research" | "contacts" | "email" | "writing";

/** Each choice is the status whose next step is the one named (`STAGE_INPUT_STATUS` on the server). */
const RESUME: Record<Step, Schemas["CompanyStatus"]> = { research: "new", contacts: "qualified", email: "contacts_found", writing: "email_ready" };
const STEPS = [
  { value: "research", label: "Research" },
  { value: "contacts", label: "Contacts" },
  { value: "email", label: "Email" },
  { value: "writing", label: "Writing" },
] as const;
/** Chosen to start with: the step that held it. A hold at the fit check leaves the choice open. */
const FROM_HOLD: Partial<Record<PolicyStage, Step>> = { contacts: "contacts", email: "email", copy: "writing", deliver: "writing" };

export function ResumeAt({ company, done, onCancel }: { company: Row; done: string; onCancel: () => void }) {
  const { mode } = useMode();
  // A job seeker calls the email step by what it finds.
  const options = STEPS.map((o) => (o.value === "email" && mode === "job" ? { ...o, label: "Address" } : o));
  const heldAt = useHeldAt(company, true);
  const [picked, setPicked] = useState<Step | null>(null);
  const step = picked ?? (heldAt ? FROM_HOLD[heldAt] : undefined) ?? null;
  const act = useAct();
  return (
    <div className="mt-4 border-t border-line pt-4">
      <div className="mb-2 text-small font-semibold text-ink-2">Resume at</div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Segmented<Step | ""> label="Resume at" value={step ?? ""} onChange={(v) => v && setPicked(v)} options={options} />
        <div className="ml-auto flex items-center gap-2">
          <Button variant="tertiary" onClick={onCancel}>
            Cancel
          </Button>
          <Button variant="primary" busy={act.isPending} disabled={!step} disabledReason="Choose where to resume first." onClick={() => step && act.mutate({ run: () => releaseHold(company.id, RESUME[step]), done })}>
            Resume
          </Button>
        </div>
      </div>
      <p className="mt-2 text-small text-muted">{step ? "The chosen step runs again." : "Pick a step. The chosen step runs again."}</p>
    </div>
  );
}
