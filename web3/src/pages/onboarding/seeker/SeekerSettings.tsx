/** Settings → Your profile for a job seeker: the sources and the profile, the same parts as in setup. */
import { useIsAdmin } from "../../../app/session";
import { Callout, Problem, Skeleton } from "../../../ui/core";
import { useToast } from "../../../ui/overlay";
import { Section } from "../../../ui/sections";
import { DraftNote, OwnAssistant, ProfileParts, useSeekerProfile } from "./Profile";
import { SourceCards, sourcesLine, useSources } from "./Sources";

export function SeekerSettings() {
  const admin = useIsAdmin();
  const toast = useToast();
  const sources = useSources();
  const p = useSeekerProfile();
  if (!admin)
    return (
      <div data-tour="seeker-profile">
        <Callout>Your profile is changed by an admin of this workspace.</Callout>
      </div>
    );
  if (sources.isError) return <Problem error={sources.error} />;
  if (!sources.data) return <Skeleton rows={8} />;
  const view = sources.data;
  return (
    <div data-tour="seeker-profile" className="min-w-0 space-y-3">
      <DraftNote p={p} ready={view.ready} />
      <OwnAssistant p={p} />
      <ProfileParts p={p} onSaved={() => toast({ tone: "good", title: "Profile saved and confirmed" })} />
      <Section id="sources" title="What we read about you" summary={sourcesLine(view)} defaultOpen={!view.ready}>
        <SourceCards view={view} confirmed={Boolean(p.confirmedAt)} />
      </Section>
    </div>
  );
}
