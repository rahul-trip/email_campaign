/**
 * "Fill it with your own chat assistant": copy a prompt with the profile file in it, paste the
 * answer, check the changes. "Draft my profile again" fills the same table. Only the ticked rows
 * are saved, and saving confirms them (every save of the profile is a confirmation).
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ChevronDown } from "lucide-react";
import { useId, useState, type ReactNode } from "react";
import { client, ok } from "../../../api/client";
import { cx } from "../../../lib/cx";
import { Button, Card } from "../../../ui/core";
import { Textarea } from "../../../ui/form";
import { useToast } from "../../../ui/overlay";
import { Problem } from "../parts";
import { diff, promptFor, readAnswer, readNote, show, type Change, type Profile } from "./changes";
import { useSources } from "./Sources";
import { TrueCheck } from "../../onboarding/Parts";

/** `at`: when it was made, so a new one starts with every row ticked again. */
export type Proposal = { from: "assistant" | "draft"; rows: Change[]; at: number };

export const useTemplate = () =>
  useQuery({ queryKey: ["sender-template", "current"], queryFn: () => ok(client.GET("/api/settings/sender-profile/template", { params: { query: { current: true } } })) as Promise<Profile> });

function Step({ n, title, children }: { n: number; title: string; children: ReactNode }) {
  return (
    <li className="min-w-0 rounded-xl border border-line bg-surface-2 p-4">
      <p className="tnum mb-3 text-body font-semibold text-ink">
        {n} {title}
      </p>
      {children}
    </li>
  );
}

export function AssistantCard({ proposal, setProposal, open, setOpen }: { proposal: Proposal | null; setProposal: (p: Proposal | null) => void; open: boolean; setOpen: (open: boolean) => void }) {
  const template = useTemplate();
  const sources = useSources();
  const [answer, setAnswer] = useState("");
  const [copied, setCopied] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const body = useId();
  const links = (sources.data?.sources ?? []).filter((s) => s.url && s.kind !== "linkedin").map((s) => s.url as string);
  const prompt = template.data ? promptFor(template.data, links) : "";

  const copy = async () => {
    setCopyFailed(false);
    try {
      await navigator.clipboard.writeText(prompt);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopyFailed(true); // the prompt is shown below to select by hand
    }
  };
  const preview = () => {
    if (!template.data) return;
    try {
      const read = readAnswer(answer, template.data);
      const rows = diff(template.data, read.profile, Object.keys(template.data));
      const note = readNote(read);
      setProblem(rows.length ? null : note || "Nothing new: the answer says what your profile already says.");
      setNote(rows.length ? note : "");
      setProposal(rows.length ? { from: "assistant", rows, at: Date.now() } : null);
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "That answer could not be read.");
    }
  };

  return (
    <Card as="section" className="p-5" aria-labelledby={`${body}-title`}>
      <h2 id={`${body}-title`} className="text-title font-semibold text-ink">
        <button type="button" aria-expanded={open} aria-controls={body} onClick={() => setOpen(!open)} className="flex min-h-10 w-full items-center justify-between gap-3 rounded-lg text-left">
          Fill it with your own chat assistant
          <ChevronDown className={cx("size-5 shrink-0 text-muted transition-transform duration-150 motion-reduce:transition-none", open && "rotate-180")} aria-hidden />
        </button>
      </h2>
      <div id={body} hidden={!open} className="mt-4 space-y-5">
        <ol className="grid items-start gap-3 md:grid-cols-3">
          <Step n={1} title="Copy the prompt">
            <Button variant="secondary" size="sm" disabled={!prompt} onClick={() => void copy()}>
              {copied ? (
                <>
                  <Check className="size-4" aria-hidden /> Copied
                </>
              ) : (
                "Copy prompt"
              )}
            </Button>
            {template.isError && <Problem error={template.error} className="mt-2" />}
          </Step>
          <Step n={2} title="Paste the answer">
            <Textarea
              aria-label="The assistant's answer"
              rows={3}
              value={answer}
              placeholder='{"signature_title": "…"}'
              onChange={(e) => {
                setAnswer(e.target.value);
                setProblem(null);
              }}
              className="font-mono text-small"
            />
            <label className="mt-1 inline-flex min-h-8 cursor-pointer items-center text-small font-semibold text-primary hover:underline has-focus-visible:outline-2 has-focus-visible:outline-primary">
              Upload JSON
              <input
                type="file"
                accept="application/json,.json"
                className="sr-only"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (!file) return;
                  if (file.size > 100_000) return setProblem("This file is larger than 100 KB. A profile is much smaller.");
                  void file.text().then((t) => (setAnswer(t), setProblem(null)));
                }}
              />
            </label>
          </Step>
          <Step n={3} title="Check the changes">
            <Button variant="secondary" size="sm" disabled={!answer.trim() || !template.data} onClick={preview}>
              Preview changes
            </Button>
          </Step>
        </ol>
        {copyFailed && (
          <div className="space-y-1">
            <p className="text-small text-muted">This browser would not copy. Select the prompt and copy it yourself.</p>
            <Textarea readOnly rows={6} value={prompt} aria-label="The prompt" className="font-mono text-small" onFocus={(e) => e.currentTarget.select()} />
          </div>
        )}
        {problem && <Problem error={new Error(problem)} />}
        {note && <p role="status" className="text-small text-muted">{note}</p>}
        {proposal && <ChangesTable key={proposal.at} proposal={proposal} onDone={() => setProposal(null)} />}
      </div>
    </Card>
  );
}

/** The rows that would change, each ticked; only the ticked ones are saved. */
function ChangesTable({ proposal, onDone }: { proposal: Proposal; onDone: () => void }) {
  const [off, setOff] = useState<Set<string>>(new Set());
  const [sure, setSure] = useState(false);
  const queryClient = useQueryClient();
  const toast = useToast();
  const picked = proposal.rows.filter((r) => !off.has(r.key));
  const save = useMutation({
    mutationFn: () => ok(client.PUT("/api/settings/sender-profile", { body: Object.fromEntries(picked.map((r) => [r.key, r.next])) as never })),
    onSuccess: () => {
      for (const key of ["sender", "sender-template", "status", "setup"]) void queryClient.invalidateQueries({ queryKey: [key] });
      toast({ message: `Saved ${picked.length} ${picked.length === 1 ? "change" : "changes"}.` });
      onDone();
    },
  });
  const toggle = (key: string) =>
    setOff((now) => {
      const next = new Set(now);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  return (
    <div>
      <h3 className="text-body font-semibold text-ink">Changes to check</h3>
      <p className="mb-2 text-small text-muted">{proposal.from === "draft" ? "Drafted from your sources." : "From your assistant's answer."} Untick any you do not want.</p>
      <div className="relative overflow-x-auto rounded-xl border border-line">
        <table className="w-full min-w-[32rem] text-left text-body">
          <thead className="bg-surface-2 text-small font-semibold text-ink-2">
            <tr>
              <th scope="col" className="w-12 px-4 py-2">
                <span className="sr-only">Save</span>
              </th>
              <th scope="col" className="px-2 py-2">
                Field
              </th>
              <th scope="col" className="px-2 py-2">
                Now
              </th>
              <th scope="col" className="px-2 py-2">
                New
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {proposal.rows.map((row) => (
              <tr key={row.key} className="align-top">
                <td className="px-4 py-3">
                  <input type="checkbox" className="size-4 accent-primary" checked={!off.has(row.key)} onChange={() => toggle(row.key)} aria-label={`Save ${row.label}`} disabled={save.isPending} />
                </td>
                <th scope="row" className="px-2 py-3 font-medium text-ink">
                  {row.label}
                </th>
                <td className="max-w-56 px-2 py-3 text-ink-2 [overflow-wrap:anywhere]">
                  <span className="line-clamp-3">{show(row.now)}</span>
                </td>
                <td className="px-2 py-3 text-ink [overflow-wrap:anywhere]">
                  <span className="line-clamp-4">{show(row.next)}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Problem error={save.error} className="mt-3" />
      <div className="mt-3">
        <TrueCheck checked={sure} onChange={setSure} disabled={save.isPending} about="Saving confirms your whole profile, not only these changes." />
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <Button variant="secondary" busy={save.isPending} disabled={!picked.length || !sure} onClick={() => save.mutate()}>
          Save checked changes
        </Button>
        <Button variant="tertiary" disabled={save.isPending} onClick={onDone}>
          Discard
        </Button>
      </div>
    </div>
  );
}
