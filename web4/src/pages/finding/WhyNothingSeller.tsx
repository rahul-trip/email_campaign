import { Link } from "@tanstack/react-router";
import type { Schemas } from "../../api/client";
import { Notice } from "../../ui/Notice";

type Reason = Schemas["SearchReasonOut"];

/** One next step for each reason a seller's search can add nothing. */
const NEXT: Record<Reason["code"], { label: string; to: "/campaigns" | "/runs" }> = {
  too_narrow: { label: "Widen the Ideal Customer Profile (ICP)", to: "/campaigns" },
  none_in_region: { label: "Add regions to the Ideal Customer Profile (ICP)", to: "/campaigns" },
  all_contacted: { label: "Look in new places", to: "/runs" },
  over_limit: { label: "Search again with a higher limit", to: "/runs" },
  not_judged: { label: "Search again", to: "/runs" },
};

/** A seller's search that added nothing: how many companies it looked at and the likely reasons, each with one next step. */
export function WhyNothingSeller({ explanation }: { explanation: Schemas["RunExplanationOut"] }) {
  const reasons = explanation.reasons.filter((r) => (r.count ?? 0) > 0 || explanation.looked_at === 0);
  return (
    <Notice tone="info" title={explanation.looked_at ? `Looked at ${explanation.looked_at}, added none` : "It found no companies to look at"}>
      {reasons.length > 0 ? (
        <ul className="mt-1 space-y-1.5" aria-label="Why nothing was added">
          {reasons.map((r) => (
            <li key={r.code} data-reason={r.code}>
              {r.count ? <span className="tnum font-semibold">{r.count} </span> : null}
              {r.text}{" "}
              <Link to={NEXT[r.code].to} className="font-semibold text-primary-on-soft underline">
                {NEXT[r.code].label}
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <>
          Nothing stood out as the reason.{" "}
          <Link to="/campaigns" className="font-semibold text-primary-on-soft underline">
            Check your Ideal Customer Profile (ICP)
          </Link>
        </>
      )}
    </Notice>
  );
}
