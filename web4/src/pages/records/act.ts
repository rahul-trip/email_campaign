import { useState } from "react";
import { ApiProblem, type Schemas } from "../../api/client";
import { useToast } from "../../ui/overlay";
import { useRefreshAll } from "./data";

/** The server's own words for a refusal when it gave some, else a plain fallback. */
export const problemText = (e: unknown, fallback = "That didn't go through. Nothing was changed."): string =>
  e instanceof ApiProblem && e.message ? e.message : fallback;

/** What a "do not contact" did, in words; `left` is true when a draft is still in the mailbox. */
export function privacyResult(r: Schemas["PrivacyOut"]): { text: string; left: boolean } {
  const left = r.drafts_left.length;
  const drafts = (n: number) => `${n} ${n === 1 ? "draft" : "drafts"}`;
  return {
    left: left > 0,
    text: `Unsent messages cancelled: ${r.messages_cancelled}. Mailbox drafts deleted: ${r.drafts_deleted}.${left ? ` ${drafts(left)} could not be deleted: remove ${left === 1 ? "it" : "them"} from your Drafts folder.` : ""}`,
  };
}

type Opts = {
  /** The success toast; a function when it depends on how the write went. */
  done: string | (() => string);
  /** Makes the toast an undo toast; it runs this, then refreshes. */
  undo?: () => Promise<unknown>;
  fail?: string;
  /** Runs after success, before the toast. */
  after?: (result: unknown) => void;
};

/**
 * One way to run a write on the record page: the button named by `key` shows busy, a success
 * toast follows (with Undo when the server can reverse it), and an error toast says nothing changed.
 * Every cached read the change can alter is refreshed.
 */
export function useAct() {
  const toast = useToast();
  const refresh = useRefreshAll();
  const [busy, setBusy] = useState<string | null>(null);
  const run = async (key: string, fn: () => Promise<unknown>, opts: Opts): Promise<boolean> => {
    setBusy(key);
    try {
      const result = await fn();
      opts.after?.(result);
      refresh();
      const undo = opts.undo;
      toast({
        message: typeof opts.done === "function" ? opts.done() : opts.done,
        undo: undo
          ? () => {
              undo().then(
                () => {
                  refresh();
                  toast({ message: "Undone." });
                },
                () => toast({ tone: "error", message: "We couldn't undo that. Change it back by hand." }),
              );
            }
          : undefined,
      });
      return true;
    } catch (e) {
      toast({ tone: "error", message: problemText(e, opts.fail) });
      return false;
    } finally {
      setBusy(null);
    }
  };
  return { busy, run, is: (key: string) => busy === key };
}
