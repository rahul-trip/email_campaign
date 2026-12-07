import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ApiProblem, client, ok } from "../../api/client";
import { useMode } from "../../mode/ModeContext";
import { Field, Input } from "../../ui/form";
import { ConfirmDialog, useToast } from "../../ui/overlay";

/** The server's own limit for one line of the brief. */
export const RULE_OUT_MAX = 120;

/** What the workspace calls a rule-out. */
export const useRuleOutWords = () => {
  const { mode, words } = useMode();
  return { one: mode === "job" ? "deal-breaker" : "rule-out", many: mode === "job" ? "deal-breakers" : "rule-outs", brief: words.criteria };
};

/** Any brief edit forgets these, and undo does not bring them back. */
export const RULE_OUT_EFFECT = "Search finds still waiting for your decision are cleared. Undo does not bring them back.";

/** The server says why it refused (duplicate, full, no brief); anything else gets a plain line. */
export const ruleOutProblem = (e: unknown): string =>
  e instanceof ApiProblem && (e.status === 409 || e.status === 422 || e.status === 403) ? (e.fields[0]?.message ?? e.message) : "That didn't go through. Your brief is unchanged.";

/** Add a rule-out from a record to its campaign's brief; `added` raises the toast with Undo. */
export function useRuleOut(companyId: string) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const { one, brief } = useRuleOutWords();
  const path = { params: { path: { company_id: companyId } } };
  const refresh = () => {
    for (const key of ["campaigns", "brief", "runs", "run", "candidates"]) void queryClient.invalidateQueries({ queryKey: [key] });
  };
  const add = async (reason: string) => {
    const result = await ok(client.POST("/api/companies/{company_id}/rule-out", { ...path, body: { reason: reason.trim() } }));
    refresh();
    return result.rule_out;
  };
  const added = (text: string) =>
    toast({
      message: `Added ${one} to your ${brief}: '${text}'`,
      undo: () =>
        void ok(client.POST("/api/companies/{company_id}/rule-out/undo", { ...path, body: { text } })).then(
          () => {
            refresh();
            toast({ message: `Removed the ${one}.` });
          },
          (e) => toast({ tone: "error", message: ruleOutProblem(e) }),
        ),
    });
  return { add, added };
}

/** "Not a fit" on a record's page: only the brief changes, never the record or its drafts. */
export function RuleOutDialog({ companyId, name, open, onClose }: { companyId: string; name: string; open: boolean; onClose: () => void }) {
  const { words } = useMode();
  const { one, many, brief } = useRuleOutWords();
  const { add, added } = useRuleOut(companyId);
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const close = () => {
    setText("");
    setError(null);
    onClose();
  };
  const submit = async () => {
    if (!text.trim()) return setError("Say what rules a company out.");
    setBusy(true);
    setError(null);
    try {
      added(await add(text));
      close();
    } catch (e) {
      setError(ruleOutProblem(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <ConfirmDialog open={open} title={`Add to ${many}`} confirmLabel={`Add ${one}`} busy={busy} onCancel={close} onConfirm={() => void submit()}>
      <p className="mb-3 text-small text-muted">
        Adds a line to the {brief} behind {name}. {name} and its {words.messages.toLowerCase()} stay as they are. {RULE_OUT_EFFECT}
      </p>
      <Field label="What rules a company out" hint={`Up to ${RULE_OUT_MAX} characters.`} error={error}>
        {(p) => (
          <Input
            {...p}
            value={text}
            maxLength={RULE_OUT_MAX}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") void submit();
            }}
            placeholder="For example: sells only to consumers"
          />
        )}
      </Field>
    </ConfirmDialog>
  );
}
