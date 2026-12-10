import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Check, Pencil } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ApiProblem, client, ok } from "../../../api/client";
import { isViewing, useCurrent } from "../../../app/session";
import { Block, Button } from "../../../ui/core";
import { ChipEditor, Field, Input } from "../../../ui/form";
import { InfoDialog } from "../../../ui/overlay";
import { Sheet } from "../../../ui/phone";
import { usePhone } from "../../../ui/usePhone";
import { activeOf, useCampaigns } from "../../onboarding/api";
import { withDerived } from "../../settings/profile/derive";
import { useProfileSummary } from "./api";

type Prefs = { roles: string[]; where: string; notice: string };
type SaveState = { kind: "idle" } | { kind: "saving" } | { kind: "saved" } | { kind: "error"; message: string };

const NODE_TEXT = "text-small text-ink-2";

/** The profile as the person gave it. Roles may sit only in the saved search; the profile page shows them the same way. */
function useStored() {
  const sender = useQuery({ queryKey: ["sender"], queryFn: () => ok(client.GET("/api/settings/sender-profile")) });
  const campaigns = useCampaigns();
  const given = (sender.data ?? {}) as { [k: string]: unknown };
  const active = activeOf(campaigns.data);
  const shown = withDerived(given, active?.icp_description, active?.target_titles ?? []);
  const roles = Array.isArray(shown.roles_sought) ? (shown.roles_sought as string[]) : [];
  return {
    ready: Boolean(sender.data) && !campaigns.isPending,
    prefs: { roles, where: String(given.geographic_focus ?? ""), notice: String(given.notice_period ?? "") } satisfies Prefs,
  };
}

/** The "You" file-tab node: a fixed-height card (so nothing below it moves) that opens the profile sheet. */
export function ProfileNode() {
  const readOnly = isViewing(useCurrent().workspace);
  const summary = useProfileSummary();
  const stored = useStored();
  const [open, setOpen] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  const facts = [stored.prefs.roles.slice(0, 2).join(", "), stored.prefs.where].filter(Boolean).join(" · ");
  return (
    <section aria-labelledby="desk-you" data-testid="desk-you" data-tour="desk-you">
      <span className="-mb-px ml-3 inline-block rounded-t-lg border border-b-0 border-line bg-surface px-3 py-0.5 text-small font-semibold text-ink-2">You</span>
      <div className="flex h-[8.5rem] flex-col rounded-card border border-line bg-surface p-4">
        {!summary.ready || !stored.ready ? (
          <Block className="h-full" />
        ) : (
          <>
            <div className="flex items-start justify-between gap-2">
              <h2 id="desk-you" className="min-w-0 text-body-lg font-semibold text-ink">
                Your profile
                <span className="font-normal text-ink-2"> · <span className="tnum">{summary.set}</span> of <span className="tnum">{summary.total}</span> set up</span>
              </h2>
              {!readOnly && (
                <button ref={opener} type="button" onClick={() => setOpen(true)} aria-haspopup="dialog" aria-label="Edit your profile" className="inline-flex size-11 shrink-0 items-center justify-center rounded-full text-ink-2 hover:bg-surface-2 max-sm:-m-2 sm:-m-1 sm:size-9">
                  <Pencil className="size-4" aria-hidden />
                </button>
              )}
            </div>
            <p className={`mt-1 truncate ${NODE_TEXT}`}>{facts || "No roles added yet"}{summary.haveCount != null && ` · ${summary.haveCount} of 4 sources`}</p>
            {summary.nudge && (
              <Link to="/settings" search={{ tab: "sender" } as never} hash="sources" className="mt-auto truncate text-small font-medium text-primary underline underline-offset-2">
                {summary.nudge}
              </Link>
            )}
          </>
        )}
      </div>
      {open && <ProfileSheet initial={stored.prefs} onClose={() => (setOpen(false), window.setTimeout(() => opener.current?.focus(), 0))} />}
    </section>
  );
}

/** Roles, where and notice are the person's own words: each is saved as they type, without confirming the whole profile. */
function ProfileSheet({ initial, onClose }: { initial: Prefs; onClose: () => void }) {
  const phone = usePhone();
  const queryClient = useQueryClient();
  const summary = useProfileSummary();
  const [prefs, setPrefs] = useState<Prefs>(initial);
  const [state, setState] = useState<SaveState>({ kind: "idle" });
  const saved = useRef<Prefs>(initial);
  const timer = useRef<number | undefined>(undefined);
  const latest = useRef(prefs);
  latest.current = prefs;

  const flush = async () => {
    window.clearTimeout(timer.current);
    const now = latest.current;
    const was = saved.current;
    const body: { roles_sought?: string[]; geographic_focus?: string; notice_period?: string } = {};
    if (JSON.stringify(now.roles) !== JSON.stringify(was.roles)) body.roles_sought = now.roles;
    if (now.where !== was.where) body.geographic_focus = now.where;
    if (now.notice !== was.notice) body.notice_period = now.notice;
    if (!Object.keys(body).length) return;
    setState({ kind: "saving" });
    try {
      await ok(client.PATCH("/api/settings/seeker-preferences", { body }));
      saved.current = now;
      setState({ kind: "saved" });
      for (const key of ["sender", "setup", "campaigns"]) void queryClient.invalidateQueries({ queryKey: [key] });
    } catch (error) {
      setState({ kind: "error", message: error instanceof ApiProblem ? error.message : "It did not reach us. Check your connection." });
    }
  };
  const change = (next: Prefs) => {
    setPrefs(next);
    latest.current = next;
    setState({ kind: "idle" });
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => void flush(), 700);
  };
  // Closing, or leaving the page, saves what is typed: nothing waits for a save button.
  useEffect(() => () => void flush(), []); // eslint-disable-line react-hooks/exhaustive-deps

  const status = (
    <p role="status" className={`text-small ${state.kind === "error" ? "text-error" : "text-muted"}`}>
      {state.kind === "saving" ? "Saving…" : state.kind === "error" ? `Not saved: ${state.message}` : state.kind === "saved" ? <span className="inline-flex items-center gap-1"><Check className="size-3.5" aria-hidden />Saved</span> : "Saved as you type"}
    </p>
  );
  const body = (
    <div className="space-y-5">
      {status}
      <Field label="Roles" hint="The work you want. I match companies to these.">
        {() => <ChipEditor label="Roles" values={prefs.roles} onChange={(roles) => change({ ...prefs, roles })} placeholder="Add a role" max={10} maxLen={120} />}
      </Field>
      <Field label="Where I look for work" hint="In your words. Your notes say this.">{(p) => <Input {...p} value={prefs.where} maxLength={200} onChange={(e) => change({ ...prefs, where: e.target.value })} onBlur={() => void flush()} />}</Field>
      <Field label="Notice period">{(p) => <Input {...p} value={prefs.notice} maxLength={80} onChange={(e) => change({ ...prefs, notice: e.target.value })} onBlur={() => void flush()} />}</Field>
      <div>
        <h3 className="mb-1 text-small font-semibold text-ink-2">Where I read about you</h3>
        <ul className="divide-y divide-line border-y border-line">
          {summary.kinds.map((k) => (
            <li key={k.kind} className="flex items-center justify-between gap-3 py-2.5 text-body text-ink">
              {k.name}
              {k.has ? (
                <span className="text-small text-ink-2">Connected</span>
              ) : (
                <Link to="/settings" search={{ tab: "sender" } as never} hash="sources" onClick={onClose} className="text-small font-medium text-primary underline underline-offset-2">
                  Add
                </Link>
              )}
            </li>
          ))}
        </ul>
        <p className="mt-2 text-small text-muted">
          Voice, pay and the rest are in{" "}
          <Link to="/settings" search={{ tab: "sender" } as never} onClick={onClose} className="font-medium text-primary underline underline-offset-2">
            Settings
          </Link>
          .
        </p>
      </div>
    </div>
  );
  const done = (
    <Button variant="primary" className="ml-auto" onClick={onClose}>
      Done
    </Button>
  );
  return phone ? (
    <Sheet open title="Your profile" onClose={onClose} footer={done}>
      {body}
    </Sheet>
  ) : (
    <InfoDialog open title="Your profile" onClose={onClose}>
      {body}
    </InfoDialog>
  );
}
