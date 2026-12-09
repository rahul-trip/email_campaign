/**
 * Find more people at several records at once (up to 20, `POST /api/companies/find-people`): pick
 * the roles and what to do with who is found. Each record's search uses a few AI credits; one that
 * fails is reported on its own line and the rest go on.
 */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTrack } from "../../lib/track";
import { withStartups } from "../../lib/words";
import { activeOf, useCampaigns } from "../onboarding/api";
import { sizesOf } from "../../app/gate/want";
import { useEffect, useId, useRef, useState } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { useMode } from "../../mode/ModeContext";
import { Button } from "../../ui/core";
import { Thinking } from "../../ui/Thinking";
import { ChipToggle, Input, Segmented } from "../../ui/form";
import { Notice } from "../../ui/Notice";

type Reach = NonNullable<Schemas["FindPeopleIn"]["reach"]>;
export const MAX_FIND = 20; // the most the server searches at once
const MAX_ROLES = 4;
const SELLER_ROLES = ["Founder", "CEO", "CTO", "Head of Engineering", "Head of Sales", "Recruiter", "Head of Talent"];

export function FindPeopleDialog({ targets, onClose }: { targets: { id: string; name: string }[]; onClose: () => void }) {
  const { mode, words } = useMode();
  const job = mode === "job";
  const trackHook = useTrack();
  const activeSearch = activeOf(useCampaigns().data) as { icp_brief?: unknown } | undefined;
  const trackWords = withStartups(trackHook.words, sizesOf(activeSearch?.icp_brief).includes("startup"), trackHook.corporate);
  const queryClient = useQueryClient();
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [roles, setRoles] = useState<string[]>([]);
  const [custom, setCustom] = useState("");
  const [reach, setReach] = useState<Reach>("none");
  useEffect(() => {
    if (!ref.current?.open) ref.current?.showModal();
  }, []);
  const search = useMutation({
    mutationFn: () => ok(client.POST("/api/companies/find-people", { body: { company_ids: targets.map((t) => t.id), roles, reach } })),
    onSuccess: () => {
      for (const key of ["lead", "companies", "linkedin", "status", "runs"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });
  const presets = job ? trackWords.findRoles : SELLER_ROLES;
  const toggle = (r: string) => setRoles((all) => (all.includes(r) ? all.filter((x) => x !== r) : all.length < MAX_ROLES ? [...all, r] : all));
  const addCustom = () => {
    const r = custom.trim();
    if (r && roles.length < MAX_ROLES && !roles.some((x) => x.toLowerCase() === r.toLowerCase())) setRoles([...roles, r]);
    setCustom("");
  };
  const records = targets.length === 1 ? words.record.toLowerCase() : words.records.toLowerCase();
  const name = (id: string) => targets.find((t) => t.id === id)?.name ?? id;
  const result = search.data;
  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault();
        if (!search.isPending) onClose();
      }}
      className="m-auto w-[min(34rem,calc(100vw-2rem))] rounded-card border border-line bg-surface p-0 text-ink shadow-3 backdrop:bg-scrim"
    >
      <div className="max-h-[85dvh] space-y-4 overflow-y-auto p-6">
        <h2 id={titleId} className="text-heading font-semibold">
          Find more people at {targets.length} {records}
        </h2>
        {result ? (
          <>
            <ul className="divide-y divide-line rounded-xl border border-line">
              {result.leads.map((l) => (
                <li key={l.company_id} className="px-4 py-2.5 text-small">
                  <span className="font-semibold text-ink">{name(l.company_id)}</span>
                  <span className="text-ink-2"> · {l.error ? `the search failed: ${l.error}` : l.added ? `${l.added} new ${l.added === 1 ? "person" : "people"}` : "nobody new"}</span>
                  {l.people.some((p) => !p.confirmed) && <span className="block text-muted">Some are not placed at the company yet: confirm them on its page first.</span>}
                </li>
              ))}
            </ul>
            {result.queued_run_id && <p className="text-small text-ink-2">A search for their {job ? "work addresses" : "emails"} has started.</p>}
            <div className="flex justify-end">
              <Button onClick={onClose}>Done</Button>
            </div>
          </>
        ) : (
          <>
            <div>
              <p className="mb-2 text-small font-semibold text-ink">Who to look for</p>
              <div className="flex flex-wrap gap-2" role="group" aria-label="Roles">
                {[...presets, ...roles.filter((r) => !presets.includes(r))].map((r) => (
                  <ChipToggle key={r} picked={roles.includes(r)} onToggle={() => toggle(r)}>
                    {r}
                  </ChipToggle>
                ))}
              </div>
              <div className="mt-2 flex gap-2">
                <Input aria-label="Another role" placeholder="Another role, e.g. Head of Operations" value={custom} onChange={(e) => setCustom(e.target.value)} onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addCustom())} />
                <Button variant="secondary" size="sm" onClick={addCustom} disabled={!custom.trim() || roles.length >= MAX_ROLES}>
                  Add
                </Button>
              </div>
              <p className="mt-1.5 text-small text-muted">Up to {MAX_ROLES}. Leave empty to use your usual titles.</p>
            </div>
            <div>
              <p className="mb-2 text-small font-semibold text-ink">What to do with who is found</p>
              <Segmented
                label="What to do with who is found"
                value={reach}
                onChange={setReach}
                options={[
                  { value: "none", label: "Just add them" },
                  { value: "email", label: job ? "Find address" : "Find email" },
                  { value: "linkedin", label: "LinkedIn message" },
                  { value: "both", label: "Both" },
                ]}
              />
            </div>
            <p className="text-small text-muted">Each {words.record.toLowerCase()} searched uses a few AI credits.</p>
            <Thinking active={search.isPending} steps={["Looking for people with those roles", "Checking who works there now", ...(reach === "none" ? [] : [job ? "Finding their work addresses" : "Looking for their contact details"])]} every={6000} showElapsed />
            {search.isError && <Notice tone="error" title="The search didn't run. Nothing was changed." />}
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={onClose} disabled={search.isPending}>
                Cancel
              </Button>
              <Button ai busy={search.isPending} onClick={() => search.mutate()}>
                Search {targets.length} {records}
              </Button>
            </div>
          </>
        )}
      </div>
    </dialog>
  );
}
