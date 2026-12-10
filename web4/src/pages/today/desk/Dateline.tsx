import { useActiveRun, useEngine } from "../../../lib/engine";
import { phaseLabel } from "../../finding/runs";

/** What the engine is doing, in one phrase from the live search and the engine switch. No time is promised. */
export function useWorking(): { text: string; kind: "working" | "paused" | "idle" } {
  const engine = useEngine();
  const { active } = useActiveRun();
  if (!engine.loading && !engine.running) return { text: "paused", kind: "paused" };
  if (active?.status === "running") return { text: (active.phase ? phaseLabel(active.phase, "job_seeker") : undefined) ?? "working", kind: "working" };
  if (active?.status === "queued") return { text: "starting a search", kind: "working" };
  return { text: "watching", kind: "idle" };
}

/** "Thursday, December 10 · 08:30" and the live status. */
export function Dateline() {
  const now = new Date();
  const when = `${now.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" })} · ${now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`;
  const w = useWorking();
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
      <p className="text-label font-semibold tracking-wide text-muted uppercase">{when}</p>
      <p role="status" data-testid="desk-working" className={w.kind === "paused" ? "inline-flex items-center gap-1.5 text-small font-medium text-stopped" : "inline-flex items-center gap-1.5 text-small font-medium text-working"}>
        <span aria-hidden className={`size-2 shrink-0 rounded-full border-2 ${w.kind === "paused" ? "border-stopped-dot" : "border-working-dot"} ${w.kind === "paused" ? "" : "pulse-dot"}`} />
        {w.text}
      </p>
    </div>
  );
}
