import { useNavigate } from "@tanstack/react-router";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { useIsAdmin } from "../../app/session";
import { useMode } from "../../mode/ModeContext";
import { Card } from "../../ui/core";
import { Input } from "../../ui/form";
import { Notice } from "../../ui/Notice";
import { ConfirmDialog, useToast } from "../../ui/overlay";
import { privacyResult, problemText, useAct } from "./act";
import { useRefreshAll, type Company } from "./data";

// Red outline. Written out because the shared button variants set their own text colour, which would win.
const outline = "inline-flex min-h-10 items-center justify-center rounded-control border border-error/40 bg-surface px-4 text-body font-semibold text-error transition-colors duration-150 hover:border-error hover:bg-error-soft pointer-coarse:min-h-11";

/** Two irreversible steps, each behind a confirmation: never contact this company, or delete the record. */
export function DangerZone({ company }: { company: Company }) {
  const { words } = useMode();
  const admin = useIsAdmin(); // deleting a lead is for workspace admins (leads.delete)
  const record = words.record.toLowerCase();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { run, is } = useAct();
  const [open, setOpen] = useState<null | "suppress" | "delete">(null);
  const [typed, setTyped] = useState("");
  const [block, setBlock] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [suppressed, setSuppressed] = useState<{ text: string; left: boolean } | null>(null);
  const [draftsLeft, setDraftsLeft] = useState(0);
  const toast = useToast();
  const refresh = useRefreshAll();
  const path = { params: { path: { company_id: company.id } } };
  const matches = typed.trim().toLowerCase() === company.domain.toLowerCase();

  const suppress = async () => {
    const done = await run("suppress", () => ok(client.POST("/api/companies/{company_id}/suppress", path)), {
      done: `${company.domain} is on the do-not-contact list.`,
      after: (result) => setSuppressed(privacyResult(result as Schemas["PrivacyOut"])),
    });
    if (done) setOpen(null);
  };
  // Forget the deleted record only on the way out, so this page is not re-read while a dialog is open on it.
  const leave = () => {
    for (const key of ["lead", "timeline", "waterfall", "journey"]) queryClient.removeQueries({ queryKey: [key, company.id] });
    refresh();
    void navigate({ to: "/leads" });
  };
  const remove = async () => {
    if (!matches) return;
    setDeleting(true);
    try {
      const result = await ok(client.POST("/api/companies/{company_id}/delete", { ...path, body: { confirm_domain: typed.trim(), ...(block && { also_suppress_domain: true }) } }));
      setOpen(null);
      toast({ message: `${company.name ?? company.domain} was deleted.` });
      if (result.drafts_left.length) setDraftsLeft(result.drafts_left.length);
      else leave();
    } catch (e) {
      toast({ tone: "error", message: problemText(e) });
    } finally {
      setDeleting(false);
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
        {admin && (
          <button
            type="button"
            className={outline}
            onClick={() => {
              setTyped("");
              setBlock(false);
              setOpen("delete");
            }}
          >
            Delete this {record}
          </button>
        )}
      </div>
      <p className="mt-3 text-small text-ink-2">
        {admin ? `Deleting removes its people, ${words.messages.toLowerCase()} and history. You'll be asked to confirm.` : `Only a workspace admin can delete this ${record}.`}
      </p>

      {suppressed && (
        <Notice tone={suppressed.left ? "warn" : "good"} title={`${company.domain} is on the do-not-contact list`} className="mt-3">
          {suppressed.text}
        </Notice>
      )}

      <ConfirmDialog open={open === "suppress"} danger title={`Never contact ${company.domain}?`} confirmLabel="Do not contact" busy={is("suppress")} onCancel={() => setOpen(null)} onConfirm={() => void suppress()}>
        Everyone at {company.domain} goes on the do-not-contact list. Unsent {words.messages.toLowerCase()} are cancelled and any draft waiting in your mailbox is deleted. This cannot be undone: entries on Do not contact are permanent.
      </ConfirmDialog>
      <ConfirmDialog open={open === "delete"} danger title={`Delete ${company.name ?? company.domain}?`} confirmLabel={`Delete ${record}`} busy={deleting} onCancel={() => setOpen(null)} onConfirm={() => void remove()}>
        <p>Its people, addresses, {words.messages.toLowerCase()} and history are deleted for good. This cannot be undone.</p>
        <label className="mt-3 block text-small font-semibold text-ink">
          Type <span className="font-mono">{company.domain}</span> to confirm
          <Input className="mt-1" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" aria-invalid={typed !== "" && !matches} />
        </label>
        {typed !== "" && !matches && <p className="mt-1 text-small text-error">That doesn't match the website.</p>}
        <label className="mt-3 flex min-h-8 items-start gap-2 text-small text-ink">
          <input type="checkbox" className="mt-0.5 size-4 accent-primary" checked={block} onChange={(e) => setBlock(e.target.checked)} />
          <span>
            <span className="font-semibold">Also never contact {company.domain}</span>
            <span className="block text-ink-2">So it cannot be added back by mistake. Permanent.</span>
          </span>
        </label>
      </ConfirmDialog>
      <ConfirmDialog open={draftsLeft > 0} title={`The ${record} is deleted`} confirmLabel="OK" onCancel={leave} onConfirm={leave}>
        {draftsLeft} {draftsLeft === 1 ? "draft" : "drafts"} could not be removed from your mailbox. Delete {draftsLeft === 1 ? "it" : "them"} from your Drafts folder.
      </ConfirmDialog>
    </Card>
  );
}
