/** The form parts of a job seeker's screens: a labelled field with its error tied to it, tags, pills and a file box. */
import { FileUp, X } from "lucide-react";
import { useId, useRef, useState, type DragEvent, type KeyboardEvent, type ReactNode } from "react";
import { cx } from "../../../lib/cx";
import { REMOVE } from "../../../ui/PickMany";

export type FieldProps = { id: string; "aria-describedby"?: string; "aria-invalid"?: true };

/** Beside a label: this field must be filled before saving. */
export const Required = () => <span className="text-small font-medium text-muted">Required</span>;

/** A label, its control, and a hint or an error the control points at. `badge` sits beside the label. */
export function FormField({ label, hint, error, badge, className, children }: { label: string; hint?: ReactNode; error?: string; badge?: ReactNode; className?: string; children: (props: FieldProps) => ReactNode }) {
  const id = useId();
  const about = [badge && `${id}-badge`, (hint || error) && `${id}-about`].filter(Boolean).join(" ");
  return (
    <div className={cx("min-w-0", className)}>
      <div className="mb-1 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <label htmlFor={id} className="text-small font-semibold text-ink">
          {label}
        </label>
        {badge && <span id={`${id}-badge`}>{badge}</span>}
      </div>
      {children({ id, "aria-describedby": about || undefined, "aria-invalid": error ? true : undefined })}
      {(hint || error) && (
        <p id={`${id}-about`} className={cx("mt-1 text-small", error ? "font-medium text-error" : "text-muted")}>
          {error ?? hint}
        </p>
      )}
    </div>
  );
}

/** Words as tags: Enter or a comma adds one, Backspace in an empty box takes the last away. */
export function TagInput({ value, onChange, placeholder, max = 30, maxLength = 200, ...field }: FieldProps & { value: string[]; onChange: (value: string[]) => void; placeholder?: string; max?: number; maxLength?: number }) {
  const [text, setText] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const add = (typed: string) => {
    const next = [...value];
    for (const word of typed.split(/[,\n]/).map((w) => w.trim()))
      if (word && !next.some((w) => w.toLowerCase() === word.toLowerCase()) && next.length < max) next.push(word);
    if (next.length !== value.length) onChange(next);
    setText("");
  };
  const onKey = (event: KeyboardEvent<HTMLInputElement>) => {
    if ((event.key === "Enter" || event.key === ",") && !event.nativeEvent.isComposing) {
      event.preventDefault();
      add(text);
    } else if (event.key === "Backspace" && !text && value.length) onChange(value.slice(0, -1));
  };
  return (
    <div
      className={cx(
        "flex min-h-10 flex-wrap items-center gap-1.5 rounded-control border bg-surface p-1.5 transition focus-within:border-primary focus-within:shadow-[0_0_0_3px_var(--primary-soft)]",
        field["aria-invalid"] ? "border-error" : "border-line-strong",
      )}
      onClick={(event) => event.target === event.currentTarget && input.current?.focus()}
    >
      {value.map((word) => (
        <span key={word} className="inline-flex max-w-full items-center gap-1 rounded-lg bg-surface-3 py-0.5 pr-1 pl-2.5 text-body text-ink">
          <span className="min-w-0 [overflow-wrap:anywhere]">{word}</span>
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
        </span>
      ))}
      <input
        {...field}
        ref={input}
        value={text}
        maxLength={maxLength}
        disabled={value.length >= max}
        onChange={(event) => (event.target.value.includes(",") ? add(event.target.value) : setText(event.target.value))}
        onKeyDown={onKey}
        onBlur={() => add(text)}
        placeholder={value.length ? "Add another" : placeholder}
        className="h-7 min-w-32 flex-1 bg-transparent px-1 text-body text-ink outline-none placeholder:text-faint pointer-coarse:h-11"
      />
    </div>
  );
}

/** Choices of which any number can be picked: real checkboxes that look like pills. */
export function Pills({ label, hint, options, labels, value, onChange, badge }: { label: string; hint?: string; options: string[]; labels?: Record<string, string>; value: string[]; onChange: (value: string[]) => void; /** Beside the label: where the value came from. */ badge?: ReactNode }) {
  const id = useId();
  // A choice saved earlier that is no longer offered is still shown, so it can be taken away.
  const all = [...options, ...value.filter((v) => !options.includes(v))];
  return (
    <fieldset aria-describedby={hint ? id : undefined} className="min-w-0">
      <legend className="float-left text-small font-semibold text-ink">{label}</legend>
      {badge && <span className="float-right">{badge}</span>}
      {hint && (
        <p id={id} className="clear-both text-small text-muted">
          {hint}
        </p>
      )}
      <div className="clear-both flex flex-wrap gap-2 pt-2">
        {all.map((option) => {
          const on = value.includes(option);
          return (
            <label
              key={option}
              className={cx(
                "relative flex h-8 cursor-pointer items-center rounded-lg border px-3 text-small pointer-coarse:h-11 font-medium transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-primary",
                on ? "border-primary bg-primary-soft text-primary-on-soft" : "border-line-strong bg-surface text-ink-2 hover:bg-surface-2",
              )}
            >
              <input type="checkbox" checked={on} onChange={() => onChange(on ? value.filter((v) => v !== option) : [...value, option])} className="absolute inset-0 cursor-pointer opacity-0" />
              {labels?.[option] ?? option}
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

/** A file, or several with `multiple`, to click, drop or pick with the keyboard (the real file input keeps the focus). */
export function FileBox({ label, line, accept, onFiles, describedBy, compact, multiple }: { label: string; line: string; accept: string; onFiles: (files: File[]) => void; describedBy?: string; compact?: boolean; multiple?: boolean }) {
  const [over, setOver] = useState(false);
  const drop = (event: DragEvent) => {
    event.preventDefault();
    setOver(false);
    const files = [...event.dataTransfer.files];
    if (files.length) onFiles(multiple ? files : files.slice(0, 1));
  };
  return (
    <label
      onDragOver={(event) => {
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
      className={cx(
        "relative flex cursor-pointer items-center gap-3 rounded-xl border border-dashed px-4 transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-primary",
        compact ? "py-2" : "min-h-14 py-2.5",
        over ? "border-primary bg-primary-soft" : "border-line-strong bg-surface-2 hover:border-primary",
      )}
    >
      <FileUp className="size-5 shrink-0 text-primary" aria-hidden />
      <span className="min-w-0">
        <span className="block text-body font-semibold text-ink">{label}</span>
        <span className="block text-small text-muted">{line}</span>
      </span>
      <input
        type="file"
        accept={accept}
        multiple={multiple}
        aria-describedby={describedBy}
        className="absolute inset-0 cursor-pointer opacity-0"
        onChange={(event) => {
          const files = [...(event.target.files ?? [])];
          event.target.value = ""; // the same file can be tried again
          if (files.length) onFiles(files);
        }}
      />
    </label>
  );
}
