/**
 * Settings → Your profile, Job Search: what the engine knows about the person, the sources it is
 * drafted from, and two ways to fill it (a new draft, or the person's own chat assistant). Both
 * only suggest; nothing is saved until the person saves the rows they ticked.
 */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { client, ok } from "../../../api/client";
import { useMode } from "../../../mode/ModeContext";
import { Button } from "../../../ui/core";
import { Thinking } from "../../../ui/Thinking";
import { Problem, ReadOnly } from "../parts";
import { AssistantCard, useTemplate, type Proposal } from "./Assistant";
import { diff, type Profile } from "./changes";
import { hasCounted, SourcesCard, useSources } from "./Sources";

/** Why a draft was not made, in the person's words (ProfileDraftOut.reason). */
const WHY: { [reason: string]: string } = {
  no_model: "Drafting is not available right now. Fill in the profile yourself, or use your chat assistant below.",
  daily_limit: "You have drafted as often as a day allows. Try again tomorrow.",
  model_failed: "The draft did not work this time. Try again.",
  model_unavailable: "Drafting is unavailable right now — your sources were read. Try again in a few minutes, or fill in the profile yourself.",
  nothing_readable: "We could not read anything from your sources. Fill in the profile yourself, or add another source.",
};

export function JobProfile({ can, form }: { can: boolean; form: ReactNode }) {
  const { words } = useMode();
  const sources = useSources();
  const template = useTemplate();
  const queryClient = useQueryClient();
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [open, setOpen] = useState(true);
  const [nothing, setNothing] = useState(false);
  const assistant = useRef<HTMLDivElement>(null);

  // Setup check links here with #sources: bring that card into view once it is drawn.
  const scrolled = useRef(false);
  useEffect(() => {
    if (scrolled.current || !sources.data || window.location.hash !== "#sources") return;
    scrolled.current = true;
    document.getElementById("sources")?.scrollIntoView({ block: "start" });
  }, [sources.data]);

  const draft = useMutation({
    mutationFn: async () => {
      setNothing(false);
      const made = await ok(client.POST("/api/setup/profile-draft"));
      if (!made.drafted) throw new Error(WHY[made.reason ?? ""] ?? "The draft did not work this time. Try again.");
      const current = (template.data ?? (await queryClient.fetchQuery({ queryKey: ["sender-template", "current"], queryFn: () => ok(client.GET("/api/settings/sender-profile/template", { params: { query: { current: true } } })) }))) as Profile;
      return diff(current, made.fields as Profile, Object.keys(current));
    },
    onSuccess: (rows) => {
      if (!rows.length) return setNothing(true);
      setProposal({ from: "draft", rows, at: Date.now() });
      setOpen(true);
      window.setTimeout(() => assistant.current?.scrollIntoView({ block: "start", behavior: "smooth" }), 50);
    },
  });

  const ready = hasCounted(sources.data);
  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 className="text-title font-semibold text-ink">Your profile</h2>
          <p className="mt-1 text-body text-muted">What the engine knows about you. {words.messages} only use what this backs.</p>
        </div>
        {can && (
          <div className="flex max-w-xs flex-col items-start gap-1 sm:items-end sm:text-right">
            <Button variant="primary" ai busy={draft.isPending} disabled={!ready} onClick={() => draft.mutate()}>
              Draft my profile again
            </Button>
            <p className="text-small text-muted">{ready ? "Drafts from your sources. You check every change before it is saved." : "Add a source below first."}</p>
          </div>
        )}
      </div>
      {!can && <ReadOnly what="change the profile" />}
      <Thinking active={draft.isPending} steps={["Reading your sources", "Checking facts against them", "Drafting your profile"]} every={15000} showElapsed />
      <Problem error={draft.error} />
      {nothing && <p className="text-small text-muted" role="status">Nothing new: the draft says what your profile already says.</p>}
      <SourcesCard can={can} />
      {can && (
        <div ref={assistant} className="scroll-mt-4">
          <AssistantCard proposal={proposal} setProposal={setProposal} open={open} setOpen={setOpen} />
        </div>
      )}
      {form}
    </>
  );
}
