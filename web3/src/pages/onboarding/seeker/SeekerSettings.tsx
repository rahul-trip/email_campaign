/** Settings → Your profile for a job seeker: the sources and the profile, the same parts as in setup. */
import { FolderOpen } from "lucide-react";
import { useIsAdmin } from "../../../app/session";
import { SEEKER_STEPS, seekerProgress } from "../../../lib/seeker";
import { useSetup } from "../../../lib/setup";
import { Callout, Problem, Skeleton } from "../../../ui/core";
import { Guide } from "../../../ui/Guide";
import { useToast } from "../../../ui/overlay";
import { Section } from "../../../ui/sections";
import { DraftNote, ProfileForm, useSeekerProfile, whyNot } from "./Profile";
import { SourceCards, sourcesLine, useSources } from "./Sources";

export function SeekerSettings() {
  const admin = useIsAdmin();
  const toast = useToast();
  const setup = useSetup();
  const sources = useSources();
  const p = useSeekerProfile();
  if (!admin) return <Callout>Your profile is changed by an admin of this workspace.</Callout>;
  if (sources.isError) return <Problem error={sources.error} />;
  if (!sources.data || !setup.data) return <Skeleton rows={8} />;
  const view = sources.data;
  const progress = seekerProgress(setup.data.items);
  const why = whyNot(p) ?? p.draft.error?.message;
  return (
    <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
      <div className="min-w-0 xl:sticky xl:top-22 xl:order-2">
        <Guide
          value={["Every note draws on this profile, and only on what you confirmed."]}
          steps={SEEKER_STEPS}
          step={progress.next}
          done={progress.done}
          state={p.draft.isPending ? "waiting" : why ? "failed" : undefined}
          now={p.draft.isPending ? "Wait while a model reads your sources." : !view.ready ? sourcesLine(view) : why ? `${why} Fill in the form yourself.` : p.confirmedAt ? "Nothing is needed. Change a line here when it is no longer true." : "Read every line, tick the box and save."}
          then={view.ready ? "Saving confirms your profile. Notes written after that use it." : "Your profile can be saved once two sources are added."}
        />
      </div>
      <div className="min-w-0 space-y-4">
        <Section id="sources" title="What we read about you" summary={view.ready ? `${view.counted} of 4 added.` : sourcesLine(view)} icon={<FolderOpen className="size-5" />} defaultOpen={!view.ready}>
          <SourceCards view={view} />
        </Section>
        <DraftNote p={p} ready={view.ready} />
        <ProfileForm voice p={p} saveLabel="Save my profile" onSaved={() => toast({ tone: "good", title: "Profile saved and confirmed" })} />
      </div>
    </div>
  );
}
