/**
 * How often a page asks again. One map for the whole app: counts (badges, totals) every 20 seconds, lists
 * every 30, a search that is running every 5. A hidden tab pauses (`refetchIntervalInBackground: false`) and a
 * tab that comes back to the front asks at once (`refetchOnWindowFocus`, also the client default in main.tsx).
 */
export const POLL_MS = { counts: 20_000, lists: 30_000, live: 5_000 } as const;
export type PollKind = keyof typeof POLL_MS;

const base = { refetchIntervalInBackground: false, refetchOnWindowFocus: true } as const;

/** Spread into a query: `useQuery({ ..., ...poll.counts })`. */
export const poll = {
  counts: { ...base, refetchInterval: POLL_MS.counts },
  lists: { ...base, refetchInterval: POLL_MS.lists },
  live: { ...base, refetchInterval: POLL_MS.live },
} as const;

/** Quick while `isLive(data)` says something is in flight, at the list pace otherwise (or not at all with `idle: false`). */
export function pollWhile<T>(isLive: (data: T | undefined) => boolean, idle: PollKind | false = "lists") {
  return {
    ...base,
    refetchInterval: (q: { state: { data: T | undefined } }) => (isLive(q.state.data) ? POLL_MS.live : idle === false ? false : POLL_MS[idle]),
  } as const;
}
