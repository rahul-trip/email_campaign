/** The periods the page offers. The server accepts 1 to 365 days for funnel, cost and writing. */
export const PERIODS = [
  { value: "7", label: "7 days" },
  { value: "30", label: "30 days" },
  { value: "90", label: "90 days" },
  { value: "365", label: "1 year" },
] as const;
export type PeriodValue = (typeof PERIODS)[number]["value"];

export const MAX_DAYS = 365;

/** "Last 30 days", or "Last year". */
export const periodName = (days: number): string => (days === 365 ? "Last year" : `Last ${days} days`);
