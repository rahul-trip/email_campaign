/**
 * Day zero: while the server's setup list says the campaign (job search) is missing, a gate takes
 * the place of the pages. The answer is `null` until everything the gate starts from has been read,
 * so it never flashes, and a failed read leaves the app open rather than locking the person out.
 */
import { useQuery } from "@tanstack/react-query";
import { client, ok, type Schemas } from "../../api/client";
import { useSetup } from "../../lib/setup";
import { isViewing, useCurrent } from "../session";

export type GateData = {
  items: Schemas["SetupItemOut"][];
  campaigns: Schemas["CampaignOut"][];
  /** The sender profile: read for a job seeker only, whose form starts from it. */
  profile: Record<string, unknown>;
};

export function useGate(): GateData | null {
  const { workspace } = useCurrent();
  const setup = useSetup();
  const items = setup.data?.items;
  // A superadmin looking in only reads, so nothing stands in their way.
  const missing = !isViewing(workspace) && (items?.some((i) => i.key === "campaign" && i.status === "missing") ?? false);
  const seeker = workspace.kind === "job_seeker";
  const campaigns = useQuery({ queryKey: ["campaigns"], queryFn: () => ok(client.GET("/api/settings/campaigns")), enabled: missing });
  const profile = useQuery({
    queryKey: ["sender"],
    queryFn: async () => (await ok(client.GET("/api/settings/sender-profile"))) as Record<string, unknown>,
    enabled: missing && seeker,
  });
  if (!missing || !items || !campaigns.data || (seeker && !profile.data)) return null;
  return { items, campaigns: campaigns.data, profile: profile.data ?? {} };
}
