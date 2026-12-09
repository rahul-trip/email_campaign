/**
 * The guided tour: one stop per screen that matters, each pointing at that screen's place in the
 * menu. Edit here when a screen or its menu item changes.
 *
 * A step points at the first of its `targets` that is on screen (`data-tour="name"`). On a phone the
 * menu is the bottom bar, and the Find group, Learn and Settings sit under More's sheet, so those steps fall back to it. A step
 * with none of its targets on screen is skipped. Words come from the mode's dictionary.
 * Also update the "Guided tour" part of docs/USER_MANUAL.md.
 */
import type { Mode, Words } from "../mode/dictionary";

export type TourStep = {
  id: string;
  /** `data-tour` names, best first. */
  targets: string[];
  title: string;
  body: string;
};

/** The steps for a workspace, in its words. `mod` is "⌘" on a Mac, "Ctrl+" elsewhere. */
export function tourSteps(mode: Mode, words: Words, mod: string): TourStep[] {
  const messages = words.messages.toLowerCase();
  const records = words.records.toLowerCase();
  const job = mode === "job";
  return [
    {
      id: "today",
      targets: ["nav-today"],
      title: "Start each day here",
      body: `${words.home} shows the best ${messages} ready to approve, what needs you and what the engine did lately.`,
    },
    {
      id: "review",
      targets: ["nav-review"],
      title: "Approve in one keystroke",
      body: `Every ${words.message.toLowerCase()} waits here, best fit first. Edit it, ask for changes, or press A to approve (${mod}Enter while you edit). Nothing is sent until you approve.`,
    },
    {
      id: "attention",
      targets: ["nav-attention"],
      title: "Unblock what stopped",
      body: `Only ${records} the engine stopped on land here. Each says why and what you can do.`,
    },
    {
      id: "records",
      targets: ["nav-leads", "nav-more"],
      title: `Every ${words.record.toLowerCase()} in one list`,
      body: `Filter by status and ${words.score.toLowerCase()}; the filters stay in the link. Open one to see its research and why it ${job ? "fits you" : "fits"}.`,
    },
    {
      id: "searches",
      targets: ["nav-runs", "nav-more"],
      title: `Find new ${records}`,
      body: `Automatic searches run a few times a day. Start one from ${words.searches} whenever you like.`,
    },
    {
      id: "criteria",
      targets: ["nav-campaigns", "nav-more"],
      title: "Tell it who to look for",
      body: `Your ${words.criteria} decides which ${records} searches keep and how each is scored. Take this tour again from ${mod}K or your account menu.`,
    },
  ];
}
