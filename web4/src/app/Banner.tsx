import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useRouterState } from "@tanstack/react-router";
import { CircleAlert, Clock, Eye, Globe, Lock, Megaphone, PauseCircle, Settings2, Sparkles, X, type LucideIcon } from "lucide-react";
import { useState, type ReactNode } from "react";
import { client, ok } from "../api/client";
import { cx } from "../lib/cx";
import { useActiveRun, useEngine } from "../lib/engine";
import { shortDay } from "../lib/format";
import { setupDone, useSetup } from "../lib/setup";
import { useUsage } from "../lib/usage";
import { askedOn, threadSearch, useMyRequest } from "../lib/conversations";
import { AskMoreTime } from "../pages/settings/requests";
import { useMode } from "../mode/ModeContext";
import { buttonClass, Button } from "../ui/core";
import { go, isViewing, rememberWorkspace, useCurrent, useIsAdmin } from "./session";

/** At or over this share of the AI credits used, a notice says so. */
const NEAR = 0.8;
const WEEK_MS = 7 * 24 * 3600 * 1000;
/** Most urgent first: staff viewing, then errors, then what needs attention, then the rest. */
const RANK: Record<Tone, number> = { dark: 0, error: 1, "attention-line": 2, attention: 2, stopped: 2, "plain-line": 3, plain: 3 };
const DISMISSED = "outbound.announcement.dismissed";

type Tone = "dark" | "attention" | "attention-line" | "error" | "plain" | "plain-line" | "stopped";

const TONE: Record<Tone, { box: string; icon: string }> = {
  dark: { box: "bg-ink text-bg", icon: "text-bg" },
  attention: { box: "bg-attention-soft text-ink", icon: "text-attention" },
  "attention-line": { box: "border border-attention-dot/40 bg-attention-soft text-ink", icon: "text-attention" },
  error: { box: "bg-error-soft text-ink", icon: "text-error" },
  plain: { box: "bg-surface-2 text-ink", icon: "text-ink-2" },
  "plain-line": { box: "border border-line-strong bg-surface-2 text-ink", icon: "text-ink-2" },
  stopped: { box: "bg-surface-3 text-ink", icon: "text-ink-2" },
};

type Item = { key: string; tone: Tone; icon: LucideIcon; text: ReactNode; action?: ReactNode };

const link = "shrink-0 rounded-md text-body font-medium text-primary-on-soft hover:underline";

function Bar({ item }: { item: Item }) {
  const { box, icon } = TONE[item.tone];
  const Icon = item.icon;
  return (
    <div
      role={item.tone === "error" ? "alert" : "status"}
      className={cx("flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl px-4 py-3 sm:flex-nowrap sm:px-5", box)}
    >
      <Icon className={cx("size-5 shrink-0", icon)} aria-hidden />
      <p className="min-w-0 flex-1 text-body">{item.text}</p>
      {item.action}
    </div>
  );
}

function readDismissed(): string | null {
  try {
    return localStorage.getItem(DISMISSED);
  } catch {
    return null;
  }
}

/**
 * What stands between the person and their work, every one that applies, stacked, the most urgent first:
 * staff viewing, read-only, engine stopped, worker stuck, access ending, credits, country rules off,
 * an announcement, setup unfinished. Each says what it means and offers at most one action.
 */
/** `gated`: the campaign gate fills the page, and its own strip already says what setup needs. */
export function Banner({ gated = false }: { gated?: boolean }) {
  const { workspace, me } = useCurrent();
  const { words } = useMode();
  const usage = useUsage();
  const engine = useEngine();
  const worker = useActiveRun();
  const setup = useSetup();
  const admin = useIsAdmin();
  const viewing = isViewing(workspace);
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  // The Searches page shows the engine's state in its own card, so it is not said twice there.
  const onSearches = /\/runs\/?$/.test(pathname);
  // Settings says what setup still needs (the count and the next step), so the banner does not repeat it there.
  const onSetupCheck = /\/settings\/?$/.test(pathname);
  const settings = useQuery({ queryKey: ["workspace-settings"], queryFn: () => ok(client.GET("/api/settings/workspace")) });
  const [dismissed, setDismissed] = useState(readDismissed);
  // More time: asked from the banner itself; once asked, the banner says so and links to the answer.
  const moreTime = useMyRequest("more_time");
  const [askingTime, setAskingTime] = useState(false);
  const timeAction = (variant: "button" | "link") =>
    viewing ? undefined : moreTime.request ? (
      <Link to="/settings" search={threadSearch(moreTime.request.id) as never} className={link}>
        You asked for more time on {askedOn(moreTime.request.created_at)} · {moreTime.request.status === "answered" ? "Read the reply" : "Waiting"}
      </Link>
    ) : moreTime.loading ? undefined : (
      <button type="button" onClick={() => setAskingTime(true)} className={variant === "button" ? buttonClass("secondary", "sm") : link}>
        Ask for more time
      </button>
    );
  const queryClient = useQueryClient();
  const start = useMutation({
    mutationFn: () => ok(client.POST("/api/engine/start")),
    onSuccess: () => {
      for (const key of ["usage", "engine", "auto-discovery"]) void queryClient.invalidateQueries({ queryKey: [key] });
    },
  });

  const items: Item[] = [];
  const u = usage.data;

  if (viewing)
    items.push({
      key: "viewing",
      tone: "dark",
      icon: Eye,
      text: `Superadmin view of ${workspace.name}, read-only`,
      action: (
        <button
          type="button"
          onClick={() => {
            rememberWorkspace(null);
            go(me.user.platform_role ? "/admin" : "/");
          }}
          className="min-h-8 shrink-0 rounded-lg border border-bg/50 px-3 text-small font-semibold text-bg hover:bg-bg/15"
        >
          Exit
        </button>
      ),
    });

  const plan = (variant: "button" | "link") => (
    <Link to="/settings" search={{ tab: "plan" } as never} className={variant === "button" ? buttonClass("secondary", "sm") : link}>
      See your plan
    </Link>
  );

  const readOnly = u?.access === "read_only";
  if (u && readOnly)
    items.push({
      key: "read-only",
      tone: "attention-line",
      icon: Lock,
      text: `Your access ended${u.access_until ? ` on ${shortDay(u.access_until)}` : ""}. You can read everything, but nothing new is found or written.`,
      action: timeAction("button") ?? plan("button"),
    });

  if (!engine.loading && !engine.running && !onSearches) {
    const on = engine.at ? ` on ${shortDay(engine.at)}` : "";
    if (engine.by === "workspace")
      items.push({
        key: "engine",
        tone: "stopped",
        icon: PauseCircle,
        text: "The engine is stopped. Nothing new is found or written. Drafts you approve still save.",
        action:
          admin && !viewing ? (
            <Button variant="primary" size="sm" onClick={() => start.mutate()} busy={start.isPending}>
              Start the engine
            </Button>
          ) : undefined,
      });
    else if (engine.by === "platform")
      items.push({
        key: "engine",
        tone: "stopped",
        icon: PauseCircle,
        text: `Outbound staff stopped the engine for this workspace${on}. Write to Outbound support to ask why or to start it again.`,
      });
    else if (!readOnly)
      items.push({
        key: "engine",
        tone: "stopped",
        icon: PauseCircle,
        text: "The engine is stopped: your plan or access does not let it run right now. Drafts you approve still save.",
        action: plan("button"),
      });
  }

  if (worker.stuck)
    items.push({ key: "worker", tone: "error", icon: CircleAlert, text: "Searches are queued but nothing is picking them up. We're on it." });

  if (u && u.access === "full" && u.access_until) {
    const left = new Date(u.access_until).getTime() - Date.now();
    if (left > 0 && left <= WEEK_MS) {
      const days = Math.max(1, Math.ceil(left / (24 * 3600 * 1000)));
      items.push({
        key: "ending",
        tone: "attention",
        icon: Clock,
        text: `Your access ends in ${days === 1 ? "1 day" : `${days} days`}, on ${shortDay(u.access_until)}.`,
        action: timeAction("link") ?? plan("link"),
      });
    }
  }

  if (u && u.credits.allowance != null) {
    const { allowance, used_milli, remaining_milli } = u.credits;
    const left = Math.max(0, Math.floor((remaining_milli ?? 0) / 1000));
    if ((remaining_milli ?? 1) <= 0)
      items.push({ key: "credits", tone: "error", icon: Sparkles, text: "You are out of AI credits. Searches pause until credits refill; drafts already written are safe.", action: plan("button") });
    else if (allowance > 0 && used_milli / 1000 / allowance >= NEAR)
      items.push({ key: "credits", tone: "attention", icon: Sparkles, text: `${left.toLocaleString()} AI credits left. Searches pause when they reach zero.`, action: plan("link") });
  }

  // Only when the platform applies country rules and this workspace switched them off.
  if ((settings.data as { country_rules?: string } | undefined)?.country_rules === "off_by_workspace")
    items.push({
      key: "rules",
      tone: "plain",
      icon: Globe,
      text: `Country rules are off for this workspace, so no ${words.record.toLowerCase()} is held or blocked by its country. The do-not-contact list still applies.`,
      action: (
        <Link to="/compliance" className={link}>
          What are country rules?
        </Link>
      ),
    });

  const announcement = u?.announcement?.trim();
  if (announcement && announcement !== dismissed)
    items.push({
      key: "announcement",
      tone: "plain-line",
      icon: Megaphone,
      text: `From Outbound: ${announcement}`,
      action: (
        <button
          type="button"
          aria-label="Dismiss this announcement"
          onClick={() => {
            try {
              localStorage.setItem(DISMISSED, announcement);
            } catch {
              // Storage may be blocked; it is hidden for this visit only.
            }
            setDismissed(announcement);
          }}
          className="flex size-8 shrink-0 items-center justify-center rounded-lg text-ink-2 hover:bg-surface-3 hover:text-ink"
        >
          <X className="size-4.5" aria-hidden />
        </button>
      ),
    });

  if (setup.data && !setupDone(workspace.kind, setup.data) && !viewing && !onSetupCheck && !gated)
    items.push({
      key: "setup",
      tone: "plain",
      icon: Settings2,
      text: "Setup is not finished, so not everything can start yet.",
      action: (
        <Link to="/onboarding" className={link}>
          Finish setup
        </Link>
      ),
    });

  const shown = items.map((item, i) => ({ item, i })).sort((a, b) => RANK[a.item.tone] - RANK[b.item.tone] || a.i - b.i).map(({ item }) => item);
  if (!shown.length) return null;
  return (
    <div className="mb-6 space-y-3">
      {shown.map((item) => (
        <Bar key={item.key} item={item} />
      ))}
      <AskMoreTime open={askingTime} onClose={() => setAskingTime(false)} />
    </div>
  );
}
