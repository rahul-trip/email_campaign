import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { client, ok, type Schemas } from "../api/client";
import { useCurrent } from "../app/session";
import { Button } from "../ui/compat";

export type SetupItem = Schemas["SetupItemOut"];

/** What the workspace still has to set up, from the server (the same list everywhere). */
export const useSetup = () => useQuery({ queryKey: ["setup"], queryFn: () => ok(client.GET("/api/setup")) });

/** The workspace has no active campaign that says who it reaches: nothing else works yet. */
export const useNeedsCampaign = (): boolean => {
  const setup = useSetup();
  return setup.data?.items.some((i) => i.key === "campaign" && i.status === "missing") ?? false;
};

/** A job seeker whose workspace does not use country rules, so its screens leave them out. */
export function useNoCountryRules(): boolean {
  const seeker = useCurrent().workspace.kind === "job_seeker";
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")), enabled: seeker });
  return seeker && (settings.data?.country_rules === "off_by_platform" || settings.data?.country_rules === "off_by_workspace");
}

/** Open the page an item says to fix it on. */
export function useOpen() {
  const navigate = useNavigate();
  return (where: string) => {
    if (where.startsWith("settings:")) void navigate({ to: "/settings", search: { tab: where.slice(9) as "profile" | "mailboxes" } });
    else void navigate({ to: where === "campaigns" ? "/campaigns" : where === "compliance" ? "/compliance" : "/targets" });
  };
}

/** The same buttons in a job seeker's words. */
const SEEKER_LABEL: Record<string, string> = { campaigns: "Open job search", targets: "Add companies" };

const LABEL: Record<string, string> = { "settings:profile": "Fill in", "settings:mailboxes": "Open mailboxes", campaigns: "Open campaigns", compliance: "Open policies", targets: "Add leads" };

/** The checklist: a tick, a warning or a missing mark per item, and a button to fix it. */
export function SetupList({ items, onOpen }: { items: SetupItem[]; onOpen: (where: string) => void }) {
  const seeker = useCurrent().workspace.kind === "job_seeker";
  return (
    <ul className="divide-y divide-line">
      {items.map((item) => (
        <li key={item.key} className="flex items-start gap-3 py-3">
          {item.status === "ok" ? (
            <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-good" aria-label="Done" />
          ) : (
            <AlertTriangle className={`mt-0.5 size-4 shrink-0 ${item.status === "missing" ? "text-error" : "text-attention"}`} aria-label={item.status === "missing" ? "Missing" : "Worth a look"} />
          )}
          <div className="min-w-0 flex-1">
            <div className="text-body font-medium">{item.title}</div>
            <div className="text-small text-muted">{item.detail}</div>
          </div>
          {item.status !== "ok" && (
            <Button size="sm" variant="secondary" onClick={() => onOpen(item.where)}>
              {(seeker && SEEKER_LABEL[item.where]) || (LABEL[item.where] ?? "Open")}
            </Button>
          )}
        </li>
      ))}
    </ul>
  );
}
