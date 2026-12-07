/**
 * How the scores spread in bands of ten: one tone, bands under the minimum in a muted surface, and
 * a dashed line at the minimum. Screen readers get the same numbers as a table.
 */
import type { Schemas } from "../../api/client";
import { cx } from "../../lib/cx";

const bandName = (start: number) =>
  `${start} to ${start === 90 ? 100 : start + 9}`;

export function Histogram({
  bands,
  minimum,
  records,
}: {
  bands: Schemas["FitOut"]["bands"];
  minimum: number | null;
  records: string;
}) {
  const top = Math.max(1, ...bands.map((b) => b.count));
  return (
    <>
      <div aria-hidden>
        <div className="relative pt-6">
          <div className="flex h-28 items-end gap-1 border-b border-line-strong">
            {bands.map((b) => (
              <div
                key={b.start}
                className="flex h-full flex-1 items-end"
                title={`${bandName(b.start)}: ${b.count}`}
              >
                {/* A band the minimum cuts through counts as below, so the tint never overstates. */}
                <div
                  className={cx(
                    "w-full rounded-t-sm",
                    minimum !== null && b.start < minimum
                      ? "bg-surface-3"
                      : "bg-primary",
                  )}
                  style={{
                    height: `${(b.count / top) * 100}%`,
                    minHeight: b.count ? 3 : 0,
                  }}
                />
              </div>
            ))}
          </div>
          {minimum !== null && (
            <div
              className="absolute inset-y-0 border-l border-dashed border-ink-2"
              style={{ left: `${minimum}%` }}
            >
              <span
                className={cx(
                  "absolute top-0 text-small font-semibold whitespace-nowrap text-ink",
                  minimum > 55 ? "right-1.5" : "left-1.5",
                )}
              >
                Your minimum {minimum}
              </span>
            </div>
          )}
        </div>
        <div className="tnum mt-1 flex justify-between text-small text-muted">
          <span>0</span>
          <span>50</span>
          <span>100</span>
        </div>
      </div>
      <div className="sr-only">
        <table>
          <caption>
            Number of {records} by score
            {minimum !== null && `. Your minimum is ${minimum}`}
          </caption>
          <tbody>
            {bands.map((b) => (
              <tr key={b.start}>
                <th>{bandName(b.start)}</th>
                <td>{b.count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
