/** What stands in place of the pages until the workspace has an active campaign or job search. */
import { useMode } from "../../mode/ModeContext";
import { JobGate } from "./JobGate";
import { SellerGate } from "./SellerGate";
import type { GateData } from "./useGate";

export function CampaignGate({ data }: { data: GateData }) {
  return useMode().mode === "job" ? <JobGate data={data} /> : <SellerGate data={data} />;
}
