import { createContext, useContext, useLayoutEffect, type ReactNode } from "react";
import { DICTIONARY, type Mode, type Words } from "./dictionary";

type Value = { mode: Mode; words: Words };
const ModeContext = createContext<Value | null>(null);

/**
 * Tells every component under it the workspace's mode and words, and sets `<html data-mode>`, which
 * the style sheet reads to pick the mode accent. Mounted once per workspace.
 */
export function ModeProvider({ mode, children }: { mode: Mode; children: ReactNode }) {
  useLayoutEffect(() => {
    document.documentElement.dataset.mode = mode;
    return () => {
      delete document.documentElement.dataset.mode;
    };
  }, [mode]);
  return <ModeContext.Provider value={{ mode, words: DICTIONARY[mode] }}>{children}</ModeContext.Provider>;
}

export function useMode(): Value {
  const value = useContext(ModeContext);
  if (!value) throw new Error("useMode outside a workspace");
  return value;
}
