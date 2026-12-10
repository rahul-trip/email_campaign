import { Block, ErrorState } from "../../../ui/core";
import { useAway } from "./api";
import { letter } from "./words";

/** The opening paragraph: what happened since this person was last here, with the figures underlined. */
export function Letter({ since }: { since: string | null }) {
  const away = useAway(since);
  if (away.isError && !away.data) return <ErrorState title="We couldn't load what happened" onRetry={() => void away.refetch()} />;
  if (!away.data) return <Block className="h-28" />;
  return (
    <p data-testid="desk-letter" className="max-w-[34ch] text-page font-medium text-ink sm:max-w-[40ch] lg:text-title lg:leading-snug xl:text-page">
      {letter(away.data).map((p, i) =>
        typeof p === "string" ? (
          p
        ) : (
          <span key={i} className="tnum underline decoration-primary decoration-2 underline-offset-[6px]">
            {p.n}
          </span>
        ),
      )}
    </p>
  );
}
