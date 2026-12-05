/**
 * Where a suggested value comes from: the source chip ("Résumé +2") with the words read there, and
 * the note shown while a draft is being made. What we suggest and Check and confirm share them.
 */
import { Briefcase, CodeXml, FileSearch, FileText, Globe, Loader2, X } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import type { Schemas } from "../../../api/client";
import { cx } from "../../../lib/cx";
import { Skeleton } from "../../../ui/core";
import { useFocusTrap } from "../../../ui/overlay";
import { useSources } from "./Sources";

/** A source and the words read there; `value`: which of a list's values these words give. */
export type Ref = Schemas["FoundSourceRefOut"] & { value?: string };

export const KIND: Record<string, string> = { resume: "Résumé", github: "GitHub", website: "Website", linkedin: "LinkedIn", document: "Document" };
export const ICON: Record<string, typeof FileText> = { resume: FileText, github: CodeXml, website: Globe, linkedin: Briefcase, document: FileText };
/** A source in a few words: "Résumé", "GitHub · your-username", "your-site.dev". */
export const sourceName = (kind: string, label: string) => (kind === "website" ? label : kind === "github" ? `GitHub · ${label}` : (KIND[kind] ?? kind));

function useSmall() {
  const [small, setSmall] = useState(() => window.matchMedia("(max-width: 639px)").matches);
  useEffect(() => {
    const media = window.matchMedia("(max-width: 639px)");
    const on = () => setSmall(media.matches);
    media.addEventListener("change", on);
    return () => media.removeEventListener("change", on);
  }, []);
  return small;
}

/** Each source and the words read there, exactly as they stand in it. */
function Evidence({ refs }: { refs: Ref[] }) {
  return (
    <ul className="space-y-3">
      {refs.map((ref) => {
        const Icon = ICON[ref.kind] ?? FileText;
        return (
          <li key={`${ref.kind}:${ref.label}:${ref.value ?? ""}:${ref.quote}`}>
            <p className="flex items-center gap-1.5 text-small font-semibold text-ink">
              <Icon className="size-4 shrink-0 text-muted" aria-hidden />
              <span className="min-w-0 [overflow-wrap:anywhere]">
                {KIND[ref.kind] ?? ref.kind}
                {ref.label && ref.label !== KIND[ref.kind] && <span className="font-normal text-muted"> · {ref.label}</span>}
              </span>
            </p>
            {ref.value && <p className="mt-1 text-small font-medium text-ink [overflow-wrap:anywhere]">{ref.value}</p>}
            <blockquote className="mt-1 border-l-2 border-primary-line pl-2.5 font-mono text-small text-ink-2 [overflow-wrap:anywhere]">“{ref.quote}”</blockquote>
          </li>
        );
      })}
    </ul>
  );
}

/**
 * "Résumé +2": the sources that give a value. Pointing at it or tabbing to it shows the words read
 * there; a click keeps them open. On a phone a tap opens them in a sheet from the bottom.
 */
export function SourceChip({ refs, about, testid }: { refs: Ref[]; about: string; testid?: string }) {
  const [open, setOpen] = useState<null | "peek" | "pin">(null);
  const [right, setRight] = useState(false);
  const small = useSmall();
  const box = useRef<HTMLSpanElement>(null);
  const sheet = useFocusTrap<HTMLDivElement>();
  const id = useId();
  useEffect(() => {
    if (open !== "pin") return;
    const away = (event: MouseEvent) => {
      if (!small && !box.current?.contains(event.target as Node)) setOpen(null);
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(null);
    };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", escape);
    };
  }, [open, small]);
  const first = refs[0];
  if (!first) return null;
  const Icon = ICON[first.kind] ?? FileText;
  // "+2": two more sources, however many of a list's values each one gives.
  const others = new Set(refs.map((ref) => `${ref.kind}:${ref.label}`)).size - 1;
  const show = (how: "peek" | "pin") => {
    const at = box.current?.getBoundingClientRect();
    if (at) setRight(at.left + 336 > window.innerWidth);
    setOpen(how);
  };
  const peek = () => !small && open === null && show("peek");
  const unpeek = () => open === "peek" && setOpen(null);
  return (
    <span ref={box} className="relative inline-flex" onMouseEnter={peek} onMouseLeave={unpeek}>
      <button
        type="button"
        data-testid={testid}
        data-source-chip
        aria-expanded={open === "pin"}
        aria-controls={open ? id : undefined}
        onFocus={peek}
        onBlur={unpeek}
        onClick={() => (open === "pin" ? setOpen(null) : show("pin"))}
        className={cx(
          "press inline-flex h-6 max-w-56 items-center gap-1 rounded-full border px-2 text-small font-semibold whitespace-nowrap transition-colors pointer-coarse:h-11 pointer-coarse:px-3",
          open === "pin" ? "border-primary bg-primary-soft text-primary-on-soft" : "border-line-strong bg-surface text-ink-2 hover:border-primary hover:text-ink",
        )}
      >
        <Icon className="size-3.5 shrink-0" aria-hidden />
        <span className="truncate">{sourceName(first.kind, first.label)}</span>
        {others > 0 && <span className="tnum text-muted">+{others}</span>}
        <span className="sr-only">: where {about} comes from</span>
      </button>
      {open && !small && (
        <span id={id} role="group" aria-label={`Where ${about} comes from`} data-testid="evidence" className={cx("absolute top-full z-30 mt-1 block w-80 rounded-xl border border-line bg-surface p-3 text-left font-normal whitespace-normal shadow-3", right ? "right-0" : "left-0")}>
          <Evidence refs={refs} />
          <span className="mt-2 block text-small text-muted">{open === "pin" ? "Kept open. Click the chip or press Esc to close." : "Read word for word in your source. Click to keep this open."}</span>
        </span>
      )}
      {open === "pin" &&
        small &&
        createPortal(
          <div className="fixed inset-0 z-50">
            <div className="absolute inset-0 animate-fade bg-scrim" onClick={() => setOpen(null)} aria-hidden />
            <div ref={sheet} id={id} role="dialog" aria-modal="true" aria-label={`Where ${about} comes from`} tabIndex={-1} data-testid="evidence-sheet" className="absolute inset-x-0 bottom-0 max-h-[75vh] animate-rise overflow-y-auto rounded-t-2xl border-t border-line bg-surface px-4 pt-4 pb-6 outline-none">
              <div className="mb-3 flex items-center justify-between gap-3">
                <h2 className="text-heading font-semibold text-ink">Where {about} comes from</h2>
                <button type="button" data-close onClick={() => setOpen(null)} aria-label="Close" className="press -mr-2 flex size-11 shrink-0 items-center justify-center rounded-lg text-muted hover:bg-surface-2 hover:text-ink">
                  <X className="size-5" aria-hidden />
                </button>
              </div>
              <Evidence refs={refs} />
              <p className="mt-3 text-small text-muted">Read word for word in your source.</p>
            </div>
          </div>,
          document.body,
        )}
    </span>
  );
}

export const Tag = ({ tone, children }: { tone: "attention" | "good" | "neutral"; children: ReactNode }) => (
  <span className={cx("inline-flex h-6 shrink-0 items-center gap-1 rounded-full px-2 text-small font-semibold whitespace-nowrap", tone === "attention" ? "bg-attention-soft text-attention" : tone === "good" ? "bg-good-soft text-good" : "bg-surface-3 text-ink-2")}>{children}</span>
);

/** While the draft is made: what is happening, and that the page can be left or reloaded. */
export function Drafting() {
  const sources = useSources().data?.sources.filter((s) => !s.error) ?? [];
  return (
    <div className="card p-4" data-testid="found-drafting">
      <div role="status" className="flex items-start gap-3">
        <FileSearch className="mt-0.5 size-5 shrink-0 text-working" aria-hidden />
        <div className="min-w-0">
          <h2 className="text-heading font-semibold text-ink">Reading your résumé</h2>
          <p className="max-w-[68ch] text-body text-ink-2">
            We are reading {sources.length > 1 ? `your ${sources.length} sources` : "your sources"} and noting where each fact comes from. This takes about 20 seconds. You can stay here or reload the page: the draft carries on, and what we suggest opens here when it is ready.
          </p>
        </div>
      </div>
      {sources.length > 0 && (
        <ul aria-label="Being read" className="mt-3 flex flex-wrap gap-2">
          {sources.map((s) => {
            const Icon = ICON[s.kind] ?? FileText;
            return (
              <li key={s.id} className="inline-flex h-8 max-w-full items-center gap-1.5 rounded-full border border-line bg-surface-2 px-3 text-small text-ink-2">
                <Icon className="size-4 shrink-0 text-muted" aria-hidden />
                <span className="truncate">{KIND[s.kind] ?? s.kind}</span>
                <Loader2 className="size-3.5 shrink-0 animate-spin text-working" aria-hidden />
              </li>
            );
          })}
        </ul>
      )}
      <Skeleton rows={5} className="mt-4" />
    </div>
  );
}
