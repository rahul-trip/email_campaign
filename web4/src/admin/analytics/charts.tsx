/**
 * The charts of the staff Analytics pages, on recharts. Loaded only with those pages (`React.lazy`),
 * so the library stays out of the customer bundle. Series colours are the theme's chart tokens
 * (`--chart-1` to `--chart-6`, written in theme/theme.toml), so both themes work.
 */
import { createContext, useContext, useState, type ReactNode } from "react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { cx } from "../../lib/cx";
import { dayLabel } from "./ui";

// ------------------------------------------------------------------ zoom

type Range = [string, string] | null;
const ZoomContext = createContext<{
  range: Range;
  set: (range: Range) => void;
}>({ range: null, set: () => undefined });

/** One zoom range shared by every time chart inside: drag across any of them and all follow. */
export function ZoomProvider({ children }: { children: ReactNode }) {
  const [range, set] = useState<Range>(null);
  return <ZoomContext.Provider value={{ range, set }}>{children}</ZoomContext.Provider>;
}

export function ZoomBar() {
  const { range, set } = useContext(ZoomContext);
  return (
    <div className="mb-3 flex min-h-8 flex-wrap items-center gap-2 text-small text-muted" role="status">
      {range ? (
        <>
          <span>
            Zoomed to {dayLabel(range[0])} to {dayLabel(range[1])}
          </span>
          <button type="button" onClick={() => set(null)} className="min-h-8 rounded-lg border border-line bg-surface px-3 font-semibold text-ink hover:bg-surface-2">
            Reset zoom
          </button>
        </>
      ) : (
        <span>Drag across a chart to zoom into a date range.</span>
      )}
    </div>
  );
}

type Hover = { activeLabel?: string | number } | undefined;

/** The days in range, the mouse handlers that select a range by dragging, and the shaded selection. */
function useZoomDrag(data: Row[]) {
  const { range, set } = useContext(ZoomContext);
  const [drag, setDrag] = useState<[string | null, string | null]>([null, null]);
  const shown = range ? data.filter((r) => String(r.day) >= range[0] && String(r.day) <= range[1]) : data;
  const handlers = {
    onMouseDown: (e: Hover) => {
      if (e?.activeLabel !== undefined) setDrag([String(e.activeLabel), null]);
    },
    onMouseMove: (e: Hover) => {
      if (drag[0] && e?.activeLabel !== undefined) setDrag([drag[0], String(e.activeLabel)]);
    },
    onMouseUp: () => {
      if (drag[0] && drag[1] && drag[0] !== drag[1]) set(drag[0] < drag[1] ? [drag[0], drag[1]] : [drag[1], drag[0]]);
      setDrag([null, null]);
    },
    onMouseLeave: () => setDrag([null, null]),
  };
  const area = drag[0] && drag[1] ? <ReferenceArea key="zoom" x1={drag[0]} x2={drag[1]} fill="var(--primary)" fillOpacity={0.12} stroke="var(--primary-line)" /> : null;
  return { shown, handlers, area };
}

export const PALETTE = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)", "var(--chart-5)", "var(--chart-6)"] as const;
export const colorAt = (i: number): string => PALETTE[i % PALETTE.length]!;

export type Series = {
  key: string;
  label: string;
  color: string;
  dashed?: boolean;
};
type Row = Record<string, string | number | null>;

const TICK = { fill: "var(--muted)", fontSize: 11 };
const AXIS = { stroke: "var(--line-strong)" };

/** A legend whose entries switch a series off and on. */
export function useToggle(): [Set<string>, (key: string) => void] {
  const [off, setOff] = useState<Set<string>>(new Set());
  const toggle = (key: string) =>
    setOff((now) => {
      const next = new Set(now);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  return [off, toggle];
}

export function Legend({ series, off, toggle }: { series: readonly Series[]; off?: Set<string>; toggle?: (key: string) => void }) {
  return (
    <ul className="mb-2 flex flex-wrap gap-1.5" aria-label="Legend">
      {series.map((s) => {
        const hidden = off?.has(s.key);
        const body = (
          <>
            <span aria-hidden className="size-2.5 rounded-full" style={{ background: s.color, opacity: hidden ? 0.3 : 1 }} />
            <span className={hidden ? "line-through" : undefined}>{s.label}</span>
          </>
        );
        const base = "inline-flex min-h-7 items-center gap-1.5 rounded-full border border-line bg-surface-2 px-2.5 text-small text-ink-2";
        return (
          <li key={s.key}>
            {toggle ? (
              <button type="button" aria-pressed={!hidden} onClick={() => toggle(s.key)} className={cx(base, "hover:bg-surface-3", hidden && "text-muted")}>
                {body}
              </button>
            ) : (
              <span className={base}>{body}</span>
            )}
          </li>
        );
      })}
    </ul>
  );
}

type TipProps = {
  active?: boolean;
  payload?: {
    name?: string;
    value?: number | string | null;
    color?: string;
    dataKey?: string | number;
  }[];
  label?: string | number;
};

/** The hover card: the day, then one line per series with its own colour. */
function Tip({
  active,
  payload,
  label,
  fmt,
  total,
  titles,
}: TipProps & {
  fmt: (n: number, key: string) => string;
  total?: boolean;
  titles?: boolean;
}) {
  if (!active || !payload?.length) return null;
  const rows = payload.filter((p) => p.value != null);
  const sum = rows.reduce((a, p) => a + (typeof p.value === "number" ? p.value : 0), 0);
  const heading = titles === false ? String(label) : dayLabel(String(label));
  return (
    <div role="presentation" className="rounded-lg border border-line bg-surface px-3 py-2 text-small shadow-2">
      <div className="mb-1 font-semibold text-ink">
        {heading}
        {total && rows.length > 1 ? ` · ${fmt(sum, "")}` : ""}
      </div>
      {rows.map((p) => (
        <div key={String(p.dataKey)} className="tnum flex items-center justify-between gap-4 text-ink-2">
          <span className="flex items-center gap-1.5">
            <span aria-hidden className="size-2 rounded-full" style={{ background: p.color }} />
            {p.name}
          </span>
          <span className="font-semibold text-ink">{typeof p.value === "number" ? fmt(p.value, String(p.dataKey)) : p.value}</span>
        </div>
      ))}
    </div>
  );
}

const ticks = (rows: Row[]) => (rows.length > 14 ? Math.ceil(rows.length / 6) - 1 : 0);

function Frame({ children, height = 220, label }: { children: ReactNode; height?: number; label: string }) {
  return (
    <div role="img" aria-label={label} style={{ height }} className="w-full select-none">
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        {children as never}
      </ResponsiveContainer>
    </div>
  );
}

/** Stacked areas or bars over days, one stack per series, with the legend switching series. */
export function StackedChart({
  data,
  series,
  kind = "area",
  fmt = (n: number) => n.toLocaleString(),
  label,
  height,
  whole = false,
}: {
  data: Row[];
  series: Series[];
  kind?: "area" | "bar";
  fmt?: (n: number, key: string) => string;
  label: string;
  height?: number;
  /** Counts of whole things (people): no 0.25 ticks. */
  whole?: boolean;
}) {
  const [off, toggle] = useToggle();
  const shown = series.filter((s) => !off.has(s.key));
  const zoom = useZoomDrag(data);
  const common = {
    data: zoom.shown,
    margin: { top: 6, right: 8, left: 0, bottom: 0 },
    ...zoom.handlers,
  };
  // Recharts reads its direct children only, so these are an array and not a fragment.
  const axes = [
    <CartesianGrid key="grid" stroke="var(--line)" vertical={false} />,
    <XAxis key="x" dataKey="day" tick={TICK} tickFormatter={dayLabel} interval={ticks(zoom.shown)} {...AXIS} tickLine={false} />,
    <YAxis key="y" tick={TICK} width={44} axisLine={false} tickLine={false} allowDecimals={!whole} tickFormatter={(n: number) => (n >= 1000 ? `${n / 1000}k` : String(n))} />,
    <Tooltip key="tip" content={<Tip fmt={fmt} total />} cursor={{ stroke: "var(--line-strong)" }} />,
    zoom.area,
  ];
  return (
    <>
      <Legend series={series} off={off} toggle={toggle} />
      <Frame label={label} height={height}>
        {kind === "area" ? (
          <AreaChart {...common}>
            {axes}
            {shown.map((s) => (
              <Area key={s.key} type="linear" dataKey={s.key} name={s.label} stackId="a" stroke={s.color} fill={s.color} fillOpacity={0.35} strokeWidth={1.5} isAnimationActive={false} />
            ))}
          </AreaChart>
        ) : (
          <BarChart {...common}>
            {axes}
            {shown.map((s) => (
              <Bar key={s.key} dataKey={s.key} name={s.label} stackId="a" fill={s.color} isAnimationActive={false} />
            ))}
          </BarChart>
        )}
      </Frame>
    </>
  );
}

/** Lines over days; an optional dashed threshold. */
export function LinesChart({
  data,
  series,
  fmt = (n: number) => n.toLocaleString(),
  threshold,
  thresholdLabel,
  label,
  height,
  yMax,
  legend = true,
  whole = false,
}: {
  data: Row[];
  series: Series[];
  fmt?: (n: number, key: string) => string;
  threshold?: number;
  thresholdLabel?: string;
  label: string;
  height?: number;
  yMax?: number;
  legend?: boolean;
  /** Counts of whole things (people): no 0.25 ticks. */
  whole?: boolean;
}) {
  const [off, toggle] = useToggle();
  const zoom = useZoomDrag(data);
  return (
    <>
      {legend && <Legend series={series} off={off} toggle={toggle} />}
      <Frame label={label} height={height}>
        <LineChart data={zoom.shown} margin={{ top: 6, right: 8, left: 0, bottom: 0 }} {...zoom.handlers}>
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis dataKey="day" tick={TICK} tickFormatter={dayLabel} interval={ticks(zoom.shown)} {...AXIS} tickLine={false} />
          <YAxis tick={TICK} width={60} axisLine={false} tickLine={false} allowDecimals={!whole} tickFormatter={(n: number) => fmt(n, "")} domain={[0, yMax ?? "auto"]} allowDataOverflow={false} />
          <Tooltip content={<Tip fmt={fmt} />} cursor={{ stroke: "var(--line-strong)" }} />
          {threshold !== undefined && (
            <ReferenceLine
              y={threshold}
              stroke="var(--attention)"
              strokeDasharray="5 4"
              label={{
                value: thresholdLabel ?? "",
                fill: "var(--attention)",
                fontSize: 11,
                position: "insideTopRight",
              }}
            />
          )}
          {zoom.area}
          {series
            .filter((s) => !off.has(s.key))
            .map((s) => (
              <Line
                key={s.key}
                type="linear"
                dataKey={s.key}
                name={s.label}
                stroke={s.color}
                strokeWidth={2}
                strokeDasharray={s.dashed ? "4 3" : undefined}
                dot={false}
                connectNulls
                isAnimationActive={false}
              />
            ))}
        </LineChart>
      </Frame>
    </>
  );
}

/** Horizontal bars, one per name, each its own colour (by position, or `color`). */
export function BarsChart({
  rows,
  fmt = (n: number) => n.toLocaleString(),
  label,
  color,
  selected,
  onSelect,
}: {
  rows: { name: string; value: number; color?: string }[];
  fmt?: (n: number) => string;
  label: string;
  color?: string;
  selected?: string | null;
  onSelect?: (name: string) => void;
}) {
  const height = Math.max(120, rows.length * 34 + 24);
  return (
    <Frame label={label} height={height}>
      <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 56, left: 0, bottom: 0 }}>
        <XAxis type="number" hide />
        <YAxis type="category" dataKey="name" tick={{ ...TICK, fill: "var(--ink-2)", fontSize: 12 }} width={120} axisLine={false} tickLine={false} />
        <Tooltip content={<Tip fmt={(n) => fmt(n)} titles={false} />} cursor={{ fill: "var(--surface-2)" }} />
        <Bar
          dataKey="value"
          name="Value"
          radius={4}
          barSize={14}
          isAnimationActive={false}
          label={{
            position: "right",
            fill: "var(--ink-2)",
            fontSize: 12,
            formatter: (v: unknown) => fmt(Number(v)),
          }}
          background={{ fill: "var(--surface-2)", radius: 4 }}
          cursor={onSelect ? "pointer" : undefined}
          onClick={(d: { name?: string }) => d.name && onSelect?.(d.name)}
        >
          {rows.map((r, i) => (
            <Cell key={r.name} fill={r.color ?? color ?? colorAt(i)} fillOpacity={selected && selected !== r.name ? 0.3 : 1} />
          ))}
        </Bar>
      </BarChart>
    </Frame>
  );
}

/** A small line for a table row. Plain SVG: a table may hold a hundred of them. Hover reads a day's value. */
export function Spark({ values, labels, color = "var(--chart-1)", label }: { values: number[]; labels?: string[]; color?: string; label: string }) {
  const [at, setAt] = useState<number | null>(null);
  const w = 72;
  const h = 22;
  const max = Math.max(...values, 1);
  const step = values.length > 1 ? w / (values.length - 1) : w;
  const y = (v: number) => h - 2 - (v / max) * (h - 4);
  const points = values.map((v, i) => `${(i * step).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  return (
    <span className="relative inline-block align-middle">
      <svg
        role="img"
        aria-label={label}
        width={w}
        height={h}
        viewBox={`0 0 ${w} ${h}`}
        onMouseMove={(e) => setAt(Math.max(0, Math.min(values.length - 1, Math.round((e.clientX - e.currentTarget.getBoundingClientRect().left) / step))))}
        onMouseLeave={() => setAt(null)}
      >
        <polyline points={points} fill="none" stroke={color} strokeWidth={1.5} strokeLinejoin="round" strokeLinecap="round" />
        {at !== null && <circle cx={at * step} cy={y(values[at] ?? 0)} r={2.5} fill={color} />}
      </svg>
      {at !== null && (
        <span
          role="presentation"
          className="tnum pointer-events-none absolute right-0 bottom-full z-10 mb-1 rounded-lg border border-line bg-surface px-2 py-1 text-small whitespace-nowrap text-ink shadow-2"
        >
          {labels?.[at] ? `${dayLabel(labels[at]!)}: ` : ""}
          {(values[at] ?? 0).toLocaleString()}
        </span>
      )}
    </span>
  );
}
