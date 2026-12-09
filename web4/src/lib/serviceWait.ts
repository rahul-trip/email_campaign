/** A search that is held by a service (a usage limit, or no answer): said plainly, never with a vendor or raw error. */
export function serviceWaitNote(errors: readonly (string | null | undefined)[] | undefined): { title: string; body: string } | null {
  const held = (errors ?? []).filter((e): e is string => !!e && /try again/i.test(e));
  if (!held.length) return null;
  const limit = held.some((e) => /usage limit/i.test(e));
  return {
    title: limit ? "Searching is waiting on a service limit" : "Searching is waiting on a service",
    body: limit
      ? "A service we use has reached its limit for now. Nothing is lost: the search tries again by itself, and your sample appears here once it can run."
      : "A service we use did not answer just now. Nothing is lost: the search tries again by itself.",
  };
}
