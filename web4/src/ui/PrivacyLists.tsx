/**
 * A corporate job seeker's two lists: employers not to write to (tick boxes) and names internal to an
 * employer, each with the general words used in its place. Only edits; the page around it saves.
 */
import { X } from "lucide-react";
import { useId } from "react";
import type { AvoidCompany, PrivateTerm } from "../lib/track";
import { PRIVACY_WORDS as W } from "../lib/words";
import { Input } from "./form";

export function DontContact({ values, onChange }: { values: AvoidCompany[]; onChange: (v: AvoidCompany[]) => void }) {
  const id = useId();
  return (
    <fieldset className="min-w-0">
      <legend className="text-small font-semibold text-ink-2">{W.avoid}</legend>
      <p className="mb-1 text-small text-muted">{W.avoidHint}</p>
      <ul>
        {values.map((c, i) => (
          <li key={`${c.name}:${c.domain}`}>
            <label htmlFor={`${id}-${i}`} className="flex min-h-8 cursor-pointer flex-wrap items-center gap-2 text-body text-ink pointer-coarse:min-h-11">
              <input id={`${id}-${i}`} type="checkbox" className="size-4 accent-primary" checked={c.avoid} onChange={(e) => onChange(values.map((x, j) => (j === i ? { ...x, avoid: e.target.checked } : x)))} />
              {c.name}
              <span className="text-small text-muted">{[c.domain, W.relation[c.relation]].filter(Boolean).join(" · ")}</span>
            </label>
          </li>
        ))}
      </ul>
    </fieldset>
  );
}

export function KeepPrivate({ values, onChange }: { values: PrivateTerm[]; onChange: (v: PrivateTerm[]) => void }) {
  return (
    <fieldset className="min-w-0">
      <legend className="text-small font-semibold text-ink-2">{W.terms}</legend>
      <p className="mb-1 text-small text-muted">{W.termsHint}</p>
      <ul className="space-y-2">
        {values.map((t, i) => (
          <li key={t.term} className="flex flex-wrap items-center gap-2">
            <span className="min-w-0 basis-32 text-body break-words text-ink">{t.term}</span>
            <Input className="min-w-0 flex-1 basis-48" aria-label={W.safeLabel(t.term)} value={t.safe_phrase} maxLength={200} onChange={(e) => onChange(values.map((x, j) => (j === i ? { ...x, safe_phrase: e.target.value } : x)))} />
            <button type="button" aria-label={W.remove(t.term)} onClick={() => onChange(values.filter((_, j) => j !== i))} className="inline-flex size-8 shrink-0 items-center justify-center rounded-full text-ink-2 hover:bg-surface-2 pointer-coarse:size-11">
              <X className="size-4" aria-hidden />
            </button>
          </li>
        ))}
      </ul>
    </fieldset>
  );
}
