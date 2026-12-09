/**
 * Chosen values as chips, a box to search the suggestions or type your own (Enter or a comma adds),
 * and the suggestions
 * under it while the box is in use. With `ordered`, chips are numbered and can move earlier.
 */
import { ArrowLeft, Plus, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Input } from "../../ui/form";

const SHOWN = 8;
const small = "inline-flex size-6 items-center justify-center rounded-full hover:bg-surface-2 pointer-coarse:size-9";

type Props = {
  id: string;
  "aria-describedby"?: string;
  "aria-invalid"?: boolean;
  values: string[];
  onChange: (values: string[]) => void;
  options: readonly string[];
  /** Suggestions under short headings, in this order; `options` still feeds search and typed matches. */
  groups?: readonly { label: string; options: readonly string[] }[];
  placeholder: string;
  max: number;
  ordered?: boolean;
};

export function ChipPicker({ values, onChange, options, groups, placeholder, max, ordered, ...field }: Props) {
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  // Closed after a click or a Tab elsewhere, not on blur: hiding them on blur moves the page under the click.
  useEffect(() => {
    if (!open) return;
    const away = (node: EventTarget | null) => node instanceof Node && node.isConnected && !root.current?.contains(node);
    const clicked = (e: MouseEvent) => away(e.target) && setOpen(false);
    const tabbed = (e: KeyboardEvent) => e.key === "Tab" && away(document.activeElement) && setOpen(false);
    document.addEventListener("click", clicked);
    document.addEventListener("keyup", tabbed);
    return () => {
      document.removeEventListener("click", clicked);
      document.removeEventListener("keyup", tabbed);
    };
  }, [open]);
  const full = values.length >= max;
  const has = (list: readonly string[], v: string) => list.some((x) => x.toLowerCase() === v.toLowerCase());
  const add = (typed: string) => {
    const next = [...values];
    for (const raw of typed.split(",")) {
      const word = raw.trim().slice(0, 120);
      const value = options.find((o) => o.toLowerCase() === word.toLowerCase()) ?? word;
      if (value && !has(next, value) && next.length < max) next.push(value);
    }
    if (next.length !== values.length) onChange(next);
    setText("");
  };
  const earlier = (i: number) => {
    const next = [...values];
    [next[i - 1], next[i]] = [next[i]!, next[i - 1]!];
    onChange(next);
  };
  const query = text.trim().toLowerCase();
  const found = options.filter((o) => !has(values, o) && o.toLowerCase().includes(query)).slice(0, groups ? 40 : SHOWN);
  return (
    <div
      ref={root}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget) && query) add(text); // typed but not entered still counts
      }}
    >
      {values.length > 0 && (
        <ol className="mb-2 flex flex-wrap gap-2">
          {values.map((v, i) => (
            <li key={v} className="inline-flex min-h-8 items-center gap-1 rounded-full border border-line-strong bg-surface-2 pr-1 pl-3 text-small font-medium text-ink">
              {ordered && <span className="tnum text-ink-2">{i + 1}</span>}
              <span className="[overflow-wrap:anywhere]">{v}</span>
              {ordered && i > 0 && (
                <button type="button" onClick={() => earlier(i)} aria-label={`Move ${v} earlier`} className={small}>
                  <ArrowLeft className="size-3.5" aria-hidden />
                </button>
              )}
              <button type="button" onClick={() => onChange(values.filter((x) => x !== v))} aria-label={`Remove ${v}`} className={small}>
                <X className="size-3.5" aria-hidden />
              </button>
            </li>
          ))}
        </ol>
      )}
      <Input
        {...field}
        value={text}
        disabled={full}
        placeholder={full ? `Up to ${max}` : placeholder}
        autoComplete="off"
        onFocus={() => setOpen(true)}
        onChange={(e) => (e.target.value.includes(",") ? add(e.target.value) : (setText(e.target.value), setOpen(true)))}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            add(text);
          } else if (e.key === "Escape") {
            setText("");
            setOpen(false);
          }
        }}
      />
      {open && !full && groups && found.length > 0 && (
        <div role="group" aria-label="Suggestions" className="mt-2 space-y-2">
          {[...groups, { label: "Also suggested", options: found.filter((o) => !groups.some((g) => g.options.includes(o))) }].map((g) => {
            const shown = found.filter((o) => g.options.includes(o));
            return (
              shown.length > 0 && (
                <div key={g.label}>
                  <p className="mb-1 text-small text-ink-2">{g.label}</p>
                  <div className="flex flex-wrap gap-2">
                    {shown.map((o) => (
                      <button key={o} type="button" onMouseDown={(e) => e.preventDefault()} onClick={() => add(o)} className="inline-flex min-h-7 items-center gap-1 rounded-full border border-dashed border-line-strong bg-surface px-3 text-small font-medium text-ink-2 hover:bg-surface-2 hover:text-ink pointer-coarse:min-h-11">
                        <Plus className="size-3.5" aria-hidden />
                        {o}
                      </button>
                    ))}
                  </div>
                </div>
              )
            );
          })}
        </div>
      )}
      {open && !full && !groups && found.length > 0 && (
        <div role="group" aria-label="Suggestions" className="mt-2 flex flex-wrap gap-2">
          {found.map((o) => (
            <button
              key={o}
              type="button"
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => add(o)}
              className="inline-flex min-h-7 items-center gap-1 rounded-full border border-dashed border-line-strong bg-surface px-3 text-small font-medium text-ink-2 hover:bg-surface-2 hover:text-ink pointer-coarse:min-h-11"
            >
              <Plus className="size-3.5" aria-hidden />
              {o}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
