import { useNavigate } from "@tanstack/react-router";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { client, ok } from "../../api/client";
import { useMode } from "../../mode/ModeContext";
import { Card } from "../../ui/core";
import { Input } from "../../ui/form";
import { ConfirmDialog } from "../../ui/overlay";
import { useAct } from "./act";
import type { Company } from "./data";

// Red outline. Written out because the shared button variants set their own text colour, which would win.
const outline = "inline-flex min-h-10 items-center justify-center rounded-control border border-error/40 bg-surface px-4 text-body font-semibold text-error transition-colors duration-150 hover:border-error hover:bg-error-soft pointer-coarse:min-h-11";

/** Two irreversible steps, each behind a confirmation: never contact this company, or delete the record. */
export function DangerZone({ company }: { company: Company }) {
  const { words } = useMode();
  const record = words.record.toLowerCase();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { run, is } = useAct();
  const [open, setOpen] = useState<null | "suppress" | "delete">(null);
  const [typed, setTyped] = useState("");
  const path = { params: { path: { company_id: company.id } } };
  const matches = typed.trim().toLowerCase() === company.domain.toLowerCase();

  const suppress = async () => {
    if (await run("suppress", () => ok(client.POST("/api/companies/{company_id}/suppress", path)), { done: `${company.domain} is on the do-not-contact list.` })) setOpen(null);
  };
  const remove = async () => {
    if (!matches) return;
    const done = await run("delete", () => ok(client.POST("/api/companies/{company_id}/delete", { ...path, body: { confirm_domain: typed.trim() } })), {
      done: `${company.name ?? company.domain} was deleted.`,
      after: () => {
        for (const key of ["lead", "timeline", "waterfall", "journey"]) queryClient.removeQueries({ queryKey: [key, company.id] });
      },
    });
    if (done) {
      setOpen(null);
      void navigate({ to: "/leads" });
    }
  };

  return (
    <Card as="section" aria-labelledby="danger" className="border-error/40 p-5">
      <h2 id="danger" className="mb-4 text-title font-semibold text-error">
        Danger zone
      </h2>
      <div className="flex flex-wrap gap-3">
        <button type="button" className={outline} onClick={() => setOpen("suppress")}>
          Do not contact this company
        </button>
        <button
          type="button"
          className={outline}
          onClick={() => {
            setTyped("");
            setOpen("delete");
          }}
        >
          Delete this {record}
        </button>
      </div>
      <p className="mt-3 text-small text-ink-2">Deleting removes its people, {words.messages.toLowerCase()} and history. You'll be asked to confirm.</p>

      <ConfirmDialog open={open === "suppress"} danger title={`Never contact ${company.domain}?`} confirmLabel="Do not contact" busy={is("suppress")} onCancel={() => setOpen(null)} onConfirm={() => void suppress()}>
        Everyone at {company.domain} goes on the do-not-contact list. Unsent {words.messages.toLowerCase()} are cancelled and any draft waiting in your mailbox is deleted. This cannot be undone: entries on Do not contact are permanent.
      </ConfirmDialog>
      <ConfirmDialog open={open === "delete"} danger title={`Delete ${company.name ?? company.domain}?`} confirmLabel={`Delete ${record}`} busy={is("delete")} onCancel={() => setOpen(null)} onConfirm={() => void remove()}>
        <p>Its people, addresses, {words.messages.toLowerCase()} and history are deleted for good. This cannot be undone.</p>
        <label className="mt-3 block text-small font-semibold text-ink">
          Type <span className="font-mono">{company.domain}</span> to confirm
          <Input className="mt-1" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" aria-invalid={typed !== "" && !matches} />
        </label>
        {typed !== "" && !matches && <p className="mt-1 text-small text-error">That doesn't match the website.</p>}
      </ConfirmDialog>
    </Card>
  );
}
