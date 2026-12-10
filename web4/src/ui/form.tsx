import { AlertTriangle, Check, Plus, X } from "lucide-react";
import { useId, useState, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { cx } from "../lib/cx";
import { admit, droppedNote, oneItem, pieces, splitList, type ListLimits } from "../lib/lists";
import { Tooltip } from "./Tooltip";

export const inputClass =
  "min-h-10 w-full rounded-control border border-line-strong bg-surface px-3 text-body text-ink placeholder:text-faint hover:border-ink-2 focus-visible:border-primary disabled:cursor-not-allowed disabled:bg-surface-2 disabled:text-muted aria-[invalid=true]:border-error pointer-coarse:min-h-11 max-sm:min-h-11";

/** A label, its control, a hint and the one error that belongs to it, tied together for screen readers. */
export function Field({ label, hint, error, children, className }: { label: string; hint?: ReactNode; error?: string | null; children: (props: { id: string; "aria-describedby"?: string; "aria-invalid"?: boolean }) => ReactNode; className?: string }) {
  const id = useId();
  const note = error ? `${id}-error` : hint ? `${id}-hint` : undefined;
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1 block text-small font-semibold text-ink-2">
        {label}
      </label>
      {children({ id, "aria-describedby": note, "aria-invalid": error ? true : undefined })}
      {error ? (
        <p id={`${id}-error`} role="alert" className="mt-1 flex items-start gap-1 text-small text-error">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
          {error}
        </p>
      ) : hint ? (
        <p id={`${id}-hint`} className="mt-1 text-small text-muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

export const Input = ({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) => <input className={cx(inputClass, className)} {...props} />;
export const Textarea = ({ className, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) => <textarea className={cx(inputClass, "min-h-24 py-2 leading-relaxed", className)} {...props} />;
export const Select = ({ className, ...props }: SelectHTMLAttributes<HTMLSelectElement>) => <select className={cx(inputClass, className)} {...props} />;

/** An on/off setting. The state is also written out, never only a colour. */
export function Switch({ checked, onChange, label, disabled }: { checked: boolean; onChange: (on: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={cx("relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50", checked ? "bg-primary" : "bg-surface-3")}
    >
      <span aria-hidden className={cx("size-5 rounded-full bg-on-fill shadow-1 transition-transform duration-150", checked ? "translate-x-5.5" : "translate-x-0.5")} />
    </button>
  );
}

/** One choice from a few, side by side (Too broad / Spot on / Too narrow). */
export function Segmented<T extends string>({ value, onChange, options, label }: { value: T; onChange: (value: T) => void; options: readonly { value: T; label: string }[]; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex flex-wrap gap-1 rounded-control bg-surface-2 p-1">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={o.value === value}
          onClick={() => onChange(o.value)}
          className={cx(
            "min-h-8 rounded-lg px-3 text-small font-semibold transition-colors duration-150",
            o.value === value ? "bg-surface text-ink shadow-1 outline outline-1 outline-primary-line" : "text-ink-2 hover:text-ink",
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** A pickable pill (a stage, a size, a title). Picked is a check and a border, never only a tint. */
export function ChipToggle({ picked, onToggle, children, disabled }: { picked: boolean; onToggle: () => void; children: ReactNode; disabled?: boolean }) {
  return (
    <button
      type="button"
      aria-pressed={picked}
      disabled={disabled}
      onClick={onToggle}
      className={cx(
        "inline-flex min-h-7 items-center gap-1 rounded-full border px-3 text-small font-medium transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-50",
        picked ? "border-primary bg-primary-soft text-primary-on-soft" : "border-line-strong bg-surface text-ink-2 hover:bg-surface-2",
      )}
    >
      {picked && <Check className="size-3.5" aria-hidden />}
      {children}
    </button>
  );
}


/**
 * The add box of a list: Enter or the plus adds what is typed as one item; pasting several
 * (commas, semicolons, lines, bullets, numbering) adds each as its own. `note` says what was left out.
 */
export function useListDraft(existing: string[], addItems: (items: string[]) => void, limits: ListLimits = {}) {
  const [draft, setDraft] = useState("");
  const [note, setNote] = useState("");
  const take = (items: string[], dropped: ReturnType<typeof splitList>["dropped"]) => {
    if (items.length) addItems(items);
    setNote(droppedNote(dropped, limits));
  };
  const add = () => {
    const text = oneItem(draft);
    setDraft("");
    if (!text) return;
    const r = admit([text], existing, limits);
    take(r.items, r.dropped);
  };
  const onPaste = (e: React.ClipboardEvent<HTMLInputElement>) => {
    const text = e.clipboardData.getData("text");
    if (pieces(text).length < 2 && !/[\r\n]/.test(text)) return; // one item: the box takes it as typed
    e.preventDefault();
    const { items, dropped } = splitList(draft ? `${draft}\n${text}` : text, existing, limits);
    setDraft("");
    take(items, dropped);
  };
  return { draft, setDraft, add, onPaste, note };
}

/**
 * Parsed or typed values as editable chips: each can be removed, more can be added, and one the
 * parser was unsure of is marked amber with "Needs check" so a person looks at it.
 */
export function ChipEditor({ values, onChange, label, doubtful = [], placeholder = "Add", max, maxLen }: { values: string[]; onChange: (values: string[]) => void; label: string; doubtful?: string[]; placeholder?: string; max?: number; maxLen?: number }) {
  const { draft, setDraft, add, onPaste, note } = useListDraft(values, (items) => onChange([...values, ...items]), { max, maxLen });
  return (
    <div className="flex flex-wrap items-center gap-2" role="group" aria-label={label}>
      {values.map((v) => {
        const unsure = doubtful.includes(v);
        return (
          <span key={v} className={cx("inline-flex min-h-7 items-center gap-1 rounded-full border pr-1 pl-3 text-small", unsure ? "border-attention-dot/50 bg-attention-soft text-attention" : "border-line-strong bg-surface text-ink")}>
            {unsure && <AlertTriangle className="size-3.5" aria-hidden />}
            {v}
            {unsure && <span className="text-label font-semibold">Needs check</span>}
            <button type="button" onClick={() => onChange(values.filter((x) => x !== v))} aria-label={`Remove ${v}`} className="inline-flex size-6 items-center justify-center rounded-full hover:bg-surface-3">
              <X className="size-3.5" aria-hidden />
            </button>
          </span>
        );
      })}
      <span className="inline-flex items-center gap-1">
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onPaste={onPaste}
          onBlur={add}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              add();
            }
          }}
          placeholder={placeholder}
          aria-label={`${label}: add`}
          className="min-h-7 w-32 rounded-full border border-dashed border-line-strong bg-transparent px-3 text-small text-ink placeholder:text-faint focus-visible:border-primary"
        />
        <Tooltip text={`Add to ${label}`}><button type="button" onClick={add} aria-label={`Add to ${label}`} className="inline-flex size-7 items-center justify-center rounded-full text-ink-2 hover:bg-surface-2">
          <Plus className="size-4" aria-hidden />
        </button></Tooltip>
      </span>
      {note && (
        <p role="status" className="basis-full text-small text-muted">
          {note}
        </p>
      )}
    </div>
  );
}
