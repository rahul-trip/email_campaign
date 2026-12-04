/**
 * Choose several values from many suggestions, in order ("best first"), or type your own.
 *
 * The chosen values are chips in order: each can move up or down and be removed. Under them a
 * search box filters the suggestions as you type; the suggestions are a grouped list (the first
 * few, then "Show all"), and a typed value not in the list is offered as "Add …". It follows the
 * combobox pattern: the box is a `combobox` that owns a `listbox`; arrows move through the options,
 * Enter adds (or removes a chosen one), Backspace in an empty box removes the last chip, Escape
 * clears the search. The list sits under the box, so on a phone it is one column.
 */
import { ArrowDown, ArrowUp, Check, Plus, X } from "lucide-react";
import { useId, useRef, useState, type KeyboardEvent } from "react";
import { cx } from "../lib/cx";

export type PickGroup = { label: string; options: string[] };
type Field = { id: string; "aria-describedby"?: string; "aria-invalid"?: true };

const SHOWN = 6; // suggestions shown before "Show all"
/**
 * A chip's remove button: the small × it always was, and on a touch screen a 44px target around it
 * that hangs over the chip's edge (negative margins) instead of making the chip taller.
 */
export const REMOVE = "press group flex size-6 shrink-0 items-center justify-center rounded-md text-muted hover:text-ink pointer-coarse:-my-2.5 pointer-coarse:-mr-2.5 pointer-coarse:size-11";
const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();

export function PickMany({ value, onChange, groups, placeholder, max = 30, maxLength = 200, ...field }: Field & { value: string[]; onChange: (value: string[]) => void; groups: PickGroup[]; placeholder?: string; max?: number; maxLength?: number }) {
  const [text, setText] = useState("");
  const [active, setActive] = useState(-1);
  const [all, setAll] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const list = useId();
  const query = text.trim().toLowerCase();
  const full = value.length >= max;

  // Every suggestion once, in group order; with a search, only the matches.
  const seen = new Set<string>();
  const matched = groups
    .map((g) => ({
      label: g.label,
      options: g.options.filter((o) => {
        const key = o.trim().toLowerCase();
        if (!key || seen.has(key)) return false;
        seen.add(key);
        return !query || key.includes(query);
      }),
    }))
    .filter((g) => g.options.length);
  const total = matched.reduce((n, g) => n + g.options.length, 0);
  // Without a search, the first few; "Show all" or a search shows every match.
  let room = all || query ? Infinity : SHOWN;
  const shown = matched
    .map((g) => {
      const options = g.options.slice(0, Math.max(0, room));
      room -= options.length;
      return { ...g, options };
    })
    .filter((g) => g.options.length);
  const custom = query && !groups.some((g) => g.options.some((o) => same(o, text))) && !value.some((v) => same(v, text)) ? text.trim() : null;
  // The options in the order the arrows move through them: "Add …" first.
  const flat = [...(custom ? [{ kind: "add" as const, text: custom }] : []), ...shown.flatMap((g) => g.options.map((o) => ({ kind: "pick" as const, text: o })))];
  const optionId = (i: number) => `${list}-o${i}`;

  const add = (typed: string) => {
    const next = [...value];
    for (const word of typed.split(/[,\n]/).map((w) => w.trim())) if (word && !next.some((w) => same(w, word)) && next.length < max) next.push(word.slice(0, maxLength));
    if (next.length !== value.length) onChange(next);
    setText("");
    setActive(-1);
  };
  const toggle = (option: string) => {
    if (value.some((v) => same(v, option))) onChange(value.filter((v) => !same(v, option)));
    else if (!full) onChange([...value, option]);
    setText("");
    setActive(-1);
    input.current?.focus();
  };
  const move = (i: number, by: number) => {
    const j = i + by;
    if (j < 0 || j >= value.length) return;
    const next = [...value];
    [next[i], next[j]] = [next[j]!, next[i]!];
    onChange(next);
  };
  const onKey = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.nativeEvent.isComposing) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      if (!flat.length) return;
      const step = event.key === "ArrowDown" ? 1 : -1;
      setActive((i) => (i + step + flat.length) % flat.length);
    } else if (event.key === "Enter" || event.key === ",") {
      event.preventDefault();
      const chosen = flat[active];
      if (event.key === "Enter" && chosen) {
        if (chosen.kind === "add") add(chosen.text);
        else toggle(chosen.text);
      } else add(text);
    } else if (event.key === "Escape") {
      setText("");
      setActive(-1);
    } else if (event.key === "Backspace" && !text && value.length) onChange(value.slice(0, -1));
  };

  let index = custom ? 1 : 0;
  return (
    <div className="space-y-2">
      <div
        className={cx(
          "flex min-h-10 flex-wrap items-center gap-1.5 rounded-control border bg-surface p-1.5 transition focus-within:border-primary focus-within:shadow-[0_0_0_3px_var(--primary-soft)]",
          field["aria-invalid"] ? "border-error" : "border-line-strong",
        )}
        onClick={(event) => event.target === event.currentTarget && input.current?.focus()}
      >
        {value.length > 0 && (
          <ol aria-label="Chosen, best first" className="contents">
            {value.map((word, i) => (
              <li key={word} className="inline-flex max-w-full items-center gap-0.5 rounded-lg bg-surface-3 py-0.5 pr-1 pl-2.5 text-body text-ink">
                <span className="min-w-0 [overflow-wrap:anywhere]">{word}</span>
                {value.length > 1 && (
                  <>
                    <button
                      type="button"
                      aria-label={`Move ${word} up`}
                      disabled={i === 0}
                      onClick={() => move(i, -1)}
                      className="press flex size-6 shrink-0 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-ink disabled:opacity-30 max-sm:hidden pointer-coarse:-my-2.5 pointer-coarse:size-11"
                    >
                      <ArrowUp className="size-3.5" aria-hidden />
                    </button>
                    <button
                      type="button"
                      aria-label={`Move ${word} down`}
                      disabled={i === value.length - 1}
                      onClick={() => move(i, 1)}
                      className="press flex size-6 shrink-0 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-ink disabled:opacity-30 max-sm:hidden pointer-coarse:-my-2.5 pointer-coarse:size-11"
                    >
                      <ArrowDown className="size-3.5" aria-hidden />
                    </button>
                  </>
                )}
                <button
                  type="button"
                  aria-label={`Remove ${word}`}
                  onClick={() => {
                    onChange(value.filter((w) => w !== word));
                    input.current?.focus();
                  }}
                  className={REMOVE}
                >
                  <span className="flex size-6 items-center justify-center rounded-md group-hover:bg-surface-2">
                    <X className="size-4" aria-hidden />
                  </span>
                </button>
              </li>
            ))}
          </ol>
        )}
        <input
          {...field}
          ref={input}
          role="combobox"
          aria-expanded={flat.length > 0}
          aria-controls={list}
          aria-autocomplete="list"
          aria-activedescendant={active >= 0 ? optionId(active) : undefined}
          value={text}
          maxLength={maxLength}
          disabled={full}
          onChange={(event) => {
            if (event.target.value.includes(",")) add(event.target.value);
            else {
              setText(event.target.value);
              setActive(-1);
            }
          }}
          onKeyDown={onKey}
          placeholder={full ? `Up to ${max}` : value.length ? "Search or add another" : placeholder}
          className="h-7 min-w-32 flex-1 bg-transparent px-1 text-body text-ink outline-none placeholder:text-faint pointer-coarse:h-11"
        />
      </div>
      {flat.length > 0 && (
        <div className="rounded-control border border-line bg-surface-2 p-1.5">
          <div id={list} role="listbox" aria-multiselectable="true" aria-label="Suggestions">
            {custom && (
              <div
                id={optionId(0)}
                role="option"
                aria-selected={false}
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => add(custom)}
                className={cx("flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-body text-ink", active === 0 ? "bg-primary-soft" : "hover:bg-surface-3")}
              >
                <Plus className="size-4 shrink-0 text-primary" aria-hidden /> Add “{custom}”
              </div>
            )}
            {shown.map((group) => (
              <div key={group.label} role="group" aria-label={group.label} className="mt-1 first:mt-0">
                <div aria-hidden className="px-2 pt-1 pb-0.5 text-small font-semibold text-muted">
                  {group.label}
                </div>
                <div className="flex flex-wrap gap-1">
                  {group.options.map((option) => {
                    const i = index++;
                    const on = value.some((v) => same(v, option));
                    return (
                      <div
                        key={option}
                        id={optionId(i)}
                        role="option"
                        aria-selected={on}
                        aria-disabled={!on && full ? true : undefined}
                        onMouseDown={(event) => event.preventDefault()}
                        onClick={() => toggle(option)}
                        className={cx(
                          "flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1 text-small pointer-coarse:min-h-11",
                          on ? "border-primary-line bg-primary-soft font-semibold text-primary-on-soft" : "border-line bg-surface text-ink-2 hover:border-line-strong",
                          active === i && "ring-2 ring-primary",
                        )}
                      >
                        {on ? <Check className="size-3.5" aria-hidden /> : <Plus className="size-3.5 text-muted" aria-hidden />}
                        {option}
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
          {!query && total > SHOWN && (
            <button type="button" onClick={() => setAll(!all)} className="mt-1 px-2 py-1 text-small font-semibold text-primary hover:underline pointer-coarse:min-h-11">
              {all ? "Show fewer" : `Show all (${total})`}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
