/**
 * What setup keeps while a person works: every field is written to this browser as it changes (so a
 * reload, Back or another tab loses nothing), and "Saved automatically" says when. What goes to the
 * workspace is written by the step's own forward button or, for the search brief, a moment after
 * the last edit (see `api.ts`).
 */
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearch } from "@tanstack/react-router";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { client } from "../../api/client";
import { useSetup } from "../../lib/setup";

// ------------------------------------------------------------------ the "Saved automatically" stamp

const STAMP_KEY = "ob.saved-at";
let stamp: Date | null = (() => {
  try {
    const at = Number(window.localStorage.getItem(STAMP_KEY));
    return at ? new Date(at) : null;
  } catch {
    return null;
  }
})();
const listeners = new Set<() => void>();
export function markSaved() {
  stamp = new Date();
  try {
    window.localStorage.setItem(STAMP_KEY, String(stamp.getTime()));
  } catch {
    // the stamp is only a courtesy
  }
  for (const l of listeners) l();
}
export const useSavedStamp = (): Date | null =>
  useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => stamp,
  );

// ------------------------------------------------------------------ a draft kept in this browser

const read = <T,>(key: string): Partial<T> | null => {
  try {
    const found = JSON.parse(window.localStorage.getItem(key) ?? "null");
    return found && typeof found === "object" ? (found as Partial<T>) : null;
  } catch {
    return null;
  }
};

/**
 * A step's form. Starts from `initial`, then from what this browser kept for `key` (what the person
 * typed wins over what the server said). Every change is kept at once.
 */
export function useDraft<T extends object>(key: string, initial: T): [T, (patch: Partial<T>) => void, () => void] {
  // "Start fresh" on a repeated setup: the form opens blank. Nothing is deleted until a step is saved,
  // and the server keeps what each save replaces as an earlier version.
  const fresh = useSetup().data?.reopen_mode === "fresh";
  const [value, setValue] = useState<T>(() => ({ ...(fresh ? blankOf(initial) : initial), ...(read<T>(key) ?? {}) }));
  const change = useCallback(
    (patch: Partial<T>) => {
      setValue((old) => {
        const next = { ...old, ...patch };
        try {
          window.localStorage.setItem(key, JSON.stringify(next));
        } catch {
          // private windows may refuse storage: the form still works, it is just not kept
        }
        return next;
      });
      markSaved();
    },
    [key],
  );
  const clear = useCallback(() => {
    try {
      window.localStorage.removeItem(key);
    } catch {
      // nothing to clear
    }
  }, [key]);
  return [value, change, clear];
}

/** The same shape with nothing in it: text empty, lists empty, nested objects blanked; numbers and switches stay. */
export function blankOf<T extends object>(value: T): T {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(value)) {
    if (typeof v === "string") out[k] = "";
    else if (Array.isArray(v)) out[k] = [];
    else if (v && typeof v === "object") out[k] = blankOf(v as object);
    else out[k] = v;
  }
  return out as T;
}

/** Run `fn` once, `ms` after the last change of `watch`, and never on the first render. */
export function useAfterQuiet(watch: unknown, fn: () => void, ms = 1200) {
  const first = useRef(true);
  const latest = useRef(fn);
  latest.current = fn;
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    const timer = window.setTimeout(() => latest.current(), ms);
    return () => window.clearTimeout(timer);
  }, [watch, ms]);
}

// ------------------------------------------------------------------ the step lives in the address

/** The step in `?step=` (1 to `total`), or `fallback` when the address has none. */
export function useStepParam(total: number, fallback: number): [number, (step: number) => void] {
  const navigate = useNavigate();
  const { step } = useSearch({ strict: false }) as { step?: unknown };
  const n = Number(step);
  const current = Number.isInteger(n) && n >= 1 && n <= total ? n : fallback;
  const go = useCallback(
    (to: number) => {
      void navigate({ to: "/onboarding", search: { step: to } as never });
      window.scrollTo({ top: 0 });
    },
    [navigate],
  );
  // With no step in the address, write the one chosen, so a reload stays put (not while leaving setup).
  useEffect(() => {
    if (leaving) return;
    if (!(Number.isInteger(n) && n >= 1 && n <= total)) void navigate({ to: "/onboarding", search: { step: fallback } as never, replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return [current, go];
}

/**
 * The furthest step a person has reached on this device, so going back to edit an earlier step
 * keeps every step they already passed open (and their later answers) until they come forward again.
 */
export function useReach(key: string, resume: number, step: number): number {
  const read = () => {
    try {
      return Number(window.localStorage.getItem(key)) || 0;
    } catch {
      return 0;
    }
  };
  const [seen, setSeen] = useState(read);
  const reach = Math.max(resume, step, seen);
  useEffect(() => {
    if (reach > seen) {
      setSeen(reach);
      try {
        window.localStorage.setItem(key, String(reach));
      } catch {
        /* private window: reach lasts this visit only */
      }
    }
  }, [key, reach, seen]);
  return reach;
}

// ------------------------------------------------------------------ before step 1 and after the last

/** The address of the "You're all set" screen. */
export const DONE = "done";

/**
 * Whether this browser holds anything setup kept for the workspace (a typed field, a chosen draft):
 * every key setup writes starts `ob.` and names the workspace.
 */
export function hasLocalDraft(workspaceId: string): boolean {
  try {
    for (let i = 0; i < window.localStorage.length; i++) {
      const key = window.localStorage.key(i) ?? "";
      if (key.startsWith("ob.") && key.split(".").includes(workspaceId)) return true;
    }
  } catch {
    // storage refused: nothing kept here
  }
  return false;
}

/** Forget what setup kept on this device for the workspace, so the server's saved answers fill every step. */
export function clearLocalDrafts(workspaceId: string): void {
  try {
    const keys: string[] = [];
    for (let i = 0; i < window.localStorage.length; i++) {
      const key = window.localStorage.key(i) ?? "";
      if (key.startsWith("ob.") && key.split(".").includes(workspaceId)) keys.push(key);
    }
    keys.forEach((k) => window.localStorage.removeItem(k));
  } catch {
    // storage refused: nothing kept here
  }
}

/**
 * Where setup goes when its last step is done: the "You're all set" screen. When the person set up
 * again, that also clears the reopened state (nothing else changes).
 */
export function useFinish(): () => void {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const reopened = useSetup().data?.reopened === true;
  return useCallback(() => {
    const go = () => {
      void navigate({ to: "/onboarding", search: { step: DONE } as never });
      window.scrollTo({ top: 0 });
    };
    if (!reopened) return go();
    void client.POST("/api/setup/reopen/finish").finally(() => {
      void qc.invalidateQueries({ queryKey: ["setup"] });
      go();
    });
  }, [navigate, qc, reopened]);
}

/**
 * Leave a repeated setup without going through it: the reopen ends, nothing changes, and the app
 * opens. Settings → Set up again opens it later.
 */
let leaving = false; // a skip is under way: setup must not write a step into the address meanwhile

export function useSkip(): { skip: () => void; busy: boolean } {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  const skip = useCallback(() => {
    setBusy(true);
    leaving = true;
    void client.POST("/api/setup/reopen/finish").then(async (r) => {
      // The server's answer first (no longer reopened), so the app does not lead back here.
      if (r.data) qc.setQueryData(["setup"], r.data);
      else await qc.invalidateQueries({ queryKey: ["setup"] });
      await navigate({ to: "/" });
      leaving = false;
      setBusy(false);
    });
  }, [navigate, qc]);
  return { skip, busy };
}

/** Choose how a repeated setup runs, then open step 1 with nothing left over from an earlier pass. */
export function useChooseMode(workspaceId: string): { choose: (mode: "keep" | "fresh") => void; busy: boolean } {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  const choose = useCallback(
    (mode: "keep" | "fresh") => {
      setBusy(true);
      clearLocalDrafts(workspaceId);
      void client.PUT("/api/setup/reopen", { body: { mode } }).then(async (r) => {
        if (r.data) qc.setQueryData(["setup"], r.data);
        await qc.invalidateQueries({ queryKey: ["setup"] });
        setBusy(false);
        void navigate({ to: "/onboarding", search: { step: 1 } as never });
      });
    },
    [navigate, qc, workspaceId],
  );
  return { choose, busy };
}

/** `?step=` as written in the address, before any checking. */
export const useRawStep = (): unknown => (useSearch({ strict: false }) as { step?: unknown }).step;
