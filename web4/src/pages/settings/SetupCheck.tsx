/** Settings → Setup check: the server's list of what is still to set up, one action per row. */
import { Tooltip } from "../../ui/Tooltip";
import { hint } from "../../lib/hints";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { client, ok } from "../../api/client";
import { clearLocalDrafts } from "../onboarding/store";
import { isViewing, useCurrent } from "../../app/session";
import { useSetup, type SetupItem } from "../../lib/setup";
import { useSay } from "../../lib/words";
import { useMode } from "../../mode/ModeContext";
import { StatusBadge, type StatusKind } from "../../ui/badges";
import { Block, Button, buttonClass, Card, ErrorState } from "../../ui/core";

const RANK: Record<SetupItem["status"], number> = { missing: 0, warning: 1, ok: 2 };
const PILL: Record<SetupItem["status"], { kind: StatusKind; word: string }> = {
  missing: { kind: "fail", word: "Missing" },
  warning: { kind: "check", word: "Worth a look" },
  ok: { kind: "pass", word: "Done" },
};

/** Where a row leads. `admin`: only a workspace admin can fix it (the server refuses a member). */
type Place = { to: string; search?: { [key: string]: string | number }; hash?: string; label: string; admin?: boolean };

export function SetupCheck() {
  const say = useSay();
  const { words } = useMode();
  const { workspace } = useCurrent();
  const viewing = isViewing(workspace);
  const admin = workspace.role === "admin";
  const setup = useSetup();

  const place = (item: SetupItem): Place | undefined => {
    // A job seeker's résumé and links: the Sources card on Your profile.
    if (item.key === "sources") return { to: "/settings", search: { tab: "sender" }, hash: "sources", label: "Add your sources", admin: true };
    switch (item.where) {
      case "settings:profile":
        return { to: "/settings", search: { tab: "sender" }, label: "Open your profile", admin: true };
      case "settings:mailboxes":
        return { to: "/settings", search: { tab: "mailboxes" }, label: item.status === "missing" ? "Connect a mailbox" : "Open Mailboxes" };
      case "campaigns":
        return { to: "/campaigns", label: say("Open the campaign", "Open your search") };
      case "compliance":
        return { to: "/compliance", label: "Open policies", admin: true };
      case "targets":
        return { to: "/targets", label: `Add ${words.records.toLowerCase()}` };
      default:
        return undefined; // a place this app does not know: say what is open, offer nothing
    }
  };
  const may = (to: Place) => !viewing && (admin || !to.admin);

  const heading = (
    <div>
      <h2 className="text-heading font-semibold text-ink">Setup check</h2>
      <p className="mt-1 text-body text-muted">
        {say("What the engine needs to write good emails.", "What Outbound needs to write good notes.")} Come back any time.
      </p>
    </div>
  );
  if (setup.isError && !setup.data)
    return (
      <>
        {heading}
        <ErrorState onRetry={() => void setup.refetch()} />
      </>
    );
  if (!setup.data)
    return (
      <>
        {heading}
        <Block className="h-96" />
      </>
    );

  const items = [...setup.data.items].sort((a, b) => RANK[a.status] - RANK[b.status]);
  const count = (status: SetupItem["status"]) => items.filter((i) => i.status === status).length;
  const done = count("ok");
  const missing = count("missing");
  const warnings = count("warning");
  const summary = [`${done} of ${items.length} done`, missing ? `${missing} missing` : "", warnings ? `${warnings} worth a look` : ""].filter(Boolean).join(" · ");
  // One primary button on the page: the first missing item this person can fix.
  const first = items.find((i) => {
    const to = place(i);
    return i.status === "missing" && to && may(to);
  });

  /** The row's one action. Someone who cannot fix it may still open a page they can read. */
  const action = (item: SetupItem) => {
    let to = place(item);
    if (!to) return null;
    // Looking in, nothing can be added: the list is what there is to read.
    if (viewing && item.where === "targets") to = { to: "/leads", label: "" };
    // Setup itself changes things, so it is not offered to someone who cannot.
    if (to.to === "/onboarding" && !may(to)) return viewing ? null : <span className="text-small text-muted">Admin only</span>;
    const offered = item.status !== "ok" && may(to);
    const look = offered ? buttonClass(item === first ? "primary" : "secondary") : buttonClass("tertiary", "md", "text-primary");
    return (
      <>
        {item.status !== "ok" && !offered && !viewing && <span className="text-small text-muted">Admin only</span>}
        <Link to={to.to} search={to.search as never} hash={to.hash} className={look} aria-label={offered ? undefined : `Open: ${item.title}`}>
          {offered ? to.label : "Open"}
        </Link>
      </>
    );
  };

  return (
    <>
      {heading}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <p className="tnum text-body font-semibold text-ink">{summary}</p>
        {missing > 0 && admin && !viewing && (
          <Link to="/onboarding" className={buttonClass("secondary", "sm")}>Guide me through it</Link>
        )}
        <div role="progressbar" aria-label="Setup done" aria-valuemin={0} aria-valuemax={items.length} aria-valuenow={done} aria-valuetext={`${done} of ${items.length} done`} className="h-2 w-48 overflow-hidden rounded-full bg-surface-3">
          <div className="h-full rounded-full bg-primary" style={{ width: `${items.length ? (done / items.length) * 100 : 0}%` }} />
        </div>
      </div>
      <Card className="overflow-hidden">
        <ul className="divide-y divide-line">
          {items.map((item) => (
            <li key={item.key} className="flex flex-col items-start gap-x-5 gap-y-2 px-5 py-4 sm:flex-row">
              <StatusBadge kind={PILL[item.status].kind} label={PILL[item.status].word} className="mt-0.5" />
              <div className="min-w-0 flex-1">
                <h3 className="text-heading font-semibold text-ink">{item.title}</h3>
                <p className="mt-0.5 text-small break-words text-muted">{item.detail}</p>
              </div>
              <div className="flex shrink-0 items-center gap-3 sm:self-center">{action(item)}</div>
            </li>
          ))}
        </ul>
      </Card>
      {workspace.kind === "job_seeker" && admin && !viewing && <SetUpAgain />}
    </>
  );
}

/** Reopen the five guided steps from step 1. Nothing is deleted; every step is filled from what is saved. */
function SetUpAgain() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const reopen = useMutation({
    mutationFn: () => ok(client.POST("/api/setup/reopen")),
    onSuccess: async () => {
      clearLocalDrafts(workspace.id);
      await qc.invalidateQueries({ queryKey: ["setup"] });
      void navigate({ to: "/onboarding", search: { step: 1 } as never });
    },
  });
  const { workspace } = useCurrent();
  return (
    <Card className="mt-4 flex flex-wrap items-center justify-between gap-3 p-5">
      <div>
        <h3 className="text-heading font-semibold text-ink">Set up again</h3>
        <p className="text-small text-muted">Go through the 5 setup steps again. Nothing is deleted.</p>
        {reopen.isError && <p role="alert" className="mt-1 text-small text-error">We could not open setup just now. Try again.</p>}
      </div>
      <Tooltip text={hint("setup.again")}><Button variant="secondary" busy={reopen.isPending} onClick={() => reopen.mutate()}>Set up again</Button></Tooltip>
    </Card>
  );
}
