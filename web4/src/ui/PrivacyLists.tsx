/**
 * A corporate job seeker's two lists: employers not to write to (tick boxes) and names internal to an
 * employer, each with the general words used in its place. Rows can be added by hand, for what the
 * proposals missed. Only edits; the page around it saves.
 */
import { X } from "lucide-react";
import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import type { AvoidCompany, PrivateTerm } from "../lib/track";
import { avoidGroups, groupRelation, proposalKept, setGroup, sitesText } from "./proposals";
import { PRIVACY_WORDS as W } from "../lib/words";
import { Button } from "./core";
import { Input, Select } from "./form";
import { Tooltip } from "./Tooltip";

/** Enter in an add box adds the row, and never submits the page around it. */
const onEnter = (add: () => void) => (e: KeyboardEvent) => {
  if (e.key !== "Enter") return;
  e.preventDefault();
  add();
};

const FUNCTION_END = /\b(administration|operations|support|management|executive|analyst|officer|specialist|associate|coordinator|assistant|manager)\s*$/i;

/** An entry with no website that ends in a function or job word is a job title, not a company (read after NFKC, so a
 * ligature spells its word). Only labelled: the person's saved data is never removed for them. */
export const looksLikeTitle = (name: string): boolean => FUNCTION_END.test(name.normalize("NFKC").trim().replace(/[.,;]+$/, ""));

function TitleLabel() {
  return <span className="rounded-full bg-surface-2 px-2 text-small text-muted">Looks like a job title</span>;
}

function AddCompany({ values, onChange }: { values: AvoidCompany[]; onChange: (v: AvoidCompany[]) => void }) {
  const [name, setName] = useState("");
  const [domain, setDomain] = useState("");
  const [relation, setRelation] = useState<AvoidCompany["relation"]>("current");
  const ready = Boolean(name.trim() && domain.trim());
  const add = () => {
    if (!ready || values.some((c) => c.domain.toLowerCase() === domain.trim().toLowerCase())) return;
    onChange([...values, { name: name.trim(), domain: domain.trim(), relation, avoid: true }]);
    setName("");
    setDomain("");
  };
  return (
    <div className="mt-2 flex flex-wrap items-center gap-2" onKeyDown={onEnter(add)}>
      <Input className="min-w-0 flex-1 basis-40" aria-label={W.addName} placeholder={W.addName} value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />
      <Input className="min-w-0 flex-1 basis-40" aria-label={W.addSite} placeholder="example.com" value={domain} maxLength={200} onChange={(e) => setDomain(e.target.value)} />
      <Select className="basis-44" aria-label={W.addRelation} value={relation} onChange={(e) => setRelation(e.target.value as AvoidCompany["relation"])}>
        <option value="current">{W.relation.current}</option>
        <option value="former">{W.relation.former}</option>
      </Select>
      <Button type="button" variant="secondary" disabled={!ready} onClick={add}>
        {W.addCompany}
      </Button>
    </div>
  );
}

function AddTerm({ values, onChange }: { values: PrivateTerm[]; onChange: (v: PrivateTerm[]) => void }) {
  const [term, setTerm] = useState("");
  const [phrase, setPhrase] = useState("");
  const ready = Boolean(term.trim() && phrase.trim());
  const add = () => {
    if (!ready || values.some((t) => t.term.toLowerCase() === term.trim().toLowerCase())) return;
    onChange([...values, { term: term.trim(), safe_phrase: phrase.trim(), quote: "" }]);
    setTerm("");
    setPhrase("");
  };
  return (
    <div className="mt-2 flex flex-wrap items-center gap-2" onKeyDown={onEnter(add)}>
      <Input className="min-w-0 basis-32" aria-label={W.addTermLabel} placeholder={W.addTermLabel} value={term} maxLength={80} onChange={(e) => setTerm(e.target.value)} />
      <Input className="min-w-0 flex-1 basis-48" aria-label={W.addPhrase} placeholder={W.addPhrase} value={phrase} maxLength={160} onChange={(e) => setPhrase(e.target.value)} />
      <Button type="button" variant="secondary" disabled={!ready} onClick={add}>
        {W.addTerm}
      </Button>
    </div>
  );
}

/** Rows that share a company name: one heading, one master tick and one relation for all its sites; each site keeps its own tick. */
function Group({ id, name, idx, values, onChange, row }: { id: string; name: string; idx: number[]; values: AvoidCompany[]; onChange: (v: AvoidCompany[]) => void; row: (i: number, inGroup?: boolean) => ReactNode }) {
  const [open, setOpen] = useState(false);
  const master = useRef<HTMLInputElement>(null);
  const on = idx.filter((i) => values[i]!.avoid).length;
  useEffect(() => {
    if (master.current) master.current.indeterminate = on > 0 && on < idx.length;
  }, [on, idx.length]);
  const relation = groupRelation(values, idx);
  return (
    <li className="rounded-xl border border-line px-3 py-1" data-testid="avoid-group">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <label htmlFor={id} className="flex min-h-8 min-w-0 flex-1 basis-48 cursor-pointer items-center gap-2 text-body font-semibold text-ink pointer-coarse:min-h-11">
          <input ref={master} id={id} type="checkbox" className="size-4 shrink-0 accent-primary" checked={on === idx.length} onChange={(e) => onChange(setGroup(values, idx, { avoid: e.target.checked }))} />
          <span className="min-w-0 break-words">
            {name} group <span className="font-normal text-muted">· {sitesText(idx.length)}</span>
          </span>
        </label>
        <Select className="basis-44" aria-label={W.relationFor(`${name} group`)} value={relation ?? ""} onChange={(e) => onChange(setGroup(values, idx, { relation: e.target.value as AvoidCompany["relation"] }))}>
          {relation === null && (
            <option value="" disabled>
              Mixed
            </option>
          )}
          <option value="current">{W.relation.current}</option>
          <option value="former">{W.relation.former}</option>
        </Select>
        <Button type="button" variant="tertiary" size="sm" aria-expanded={open} aria-controls={`${id}-sites`} onClick={() => setOpen(!open)}>
          {open ? "Hide sites" : "Show sites"}
        </Button>
      </div>
      {open && (
        <ul id={`${id}-sites`} className="mt-1 space-y-1 border-t border-line py-1 pl-6">
          {idx.map((i) => (
            <li key={i} className="flex flex-wrap items-center gap-2">
              {row(i, true)}
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

export { proposalKept };

export function DontContact({ values, proposals = [], onChange }: { values: AvoidCompany[]; proposals?: AvoidCompany[]; onChange: (v: AvoidCompany[]) => void }) {
  const id = useId();
  // Rows being given their website here keep the box while it is typed in.
  const [typed, setTyped] = useState<ReadonlySet<string>>(new Set());
  const set = (i: number, change: Partial<AvoidCompany>) => onChange(values.map((x, j) => (j === i ? { ...x, ...change } : x)));
  /** One site's own tick (and website box); inside a group the relation is the group's. */
  const row = (i: number, inGroup = false) => {
    const c = values[i]!;
    return (
      <>
        <label htmlFor={`${id}-${i}`} className="flex min-h-8 cursor-pointer flex-wrap items-center gap-2 text-body text-ink pointer-coarse:min-h-11">
          <input id={`${id}-${i}`} type="checkbox" className="size-4 accent-primary" checked={c.avoid} onChange={(e) => set(i, { avoid: e.target.checked })} />
          {c.name}
          {c.domain && <span className="text-small text-muted">{c.domain}</span>}
          {!c.domain && looksLikeTitle(c.name) && <TitleLabel />}
        </label>
        {!c.domain && looksLikeTitle(c.name) && (
          <Button type="button" variant="tertiary" size="sm" aria-label={`Remove ${c.name}`} onClick={() => onChange(values.filter((_, j) => j !== i))}>
            Remove
          </Button>
        )}
        {!inGroup && (
          <Select className="basis-36" aria-label={W.relationFor(c.name)} value={c.relation} onChange={(e) => set(i, { relation: e.target.value as AvoidCompany["relation"] })}>
            <option value="current">{W.relation.current}</option>
            <option value="former">{W.relation.former}</option>
          </Select>
        )}
        {c.avoid && (!c.domain || typed.has(c.name)) && (
          <Input
            className="min-w-0 flex-1 basis-40"
            aria-label={W.siteFor(c.name)}
            placeholder={W.addSite}
            value={c.domain}
            maxLength={200}
            onKeyDown={onEnter(() => {})}
            onChange={(e) => {
              setTyped((t) => new Set(t).add(c.name));
              set(i, { domain: e.target.value.trim() });
            }}
          />
        )}
      </>
    );
  };
  return (
    <fieldset className="min-w-0">
      <legend className="text-small font-semibold text-ink-2">{W.avoid}</legend>
      <p className="mb-1 text-small text-muted">{W.avoidHint}</p>
      <ul className="space-y-1">
        {avoidGroups(values).map((g) =>
          g.idx.length === 1 ? (
            <li key={`${g.idx[0]}:${g.name}`} className="flex flex-wrap items-center gap-2">
              {row(g.idx[0]!)}
            </li>
          ) : (
            <Group key={`g:${g.name}`} id={`${id}-g${g.idx[0]}`} name={g.name} idx={g.idx} values={values} onChange={onChange} row={row} />
          ),
        )}
      </ul>
      {proposals.some((c) => !values.some((v) => v.name === c.name)) && (
        <div className="mt-2" data-testid="avoid-proposals">
          <p className="text-small text-muted">From your résumé. Confirm the ones you work or worked for, then add their website.</p>
          <ul>
            {proposals.filter((c) => !values.some((v) => v.name === c.name)).map((c) => (
              <li key={c.name} className="flex flex-wrap items-center gap-2">
                <span className="text-body text-ink">{c.name}</span>
                <Select className="basis-36" aria-label={W.relationFor(c.name)} value={c.relation} onChange={(e) => onChange(proposalKept(values, c, e.target.value as AvoidCompany["relation"]))}>
  <option value="current">{W.relation.current}</option>
  <option value="former">{W.relation.former}</option>
</Select>
                <Button type="button" variant="secondary" onClick={() => onChange(proposalKept(values, c, c.relation, true))}>
                  Confirm
                </Button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <AddCompany values={values} onChange={onChange} />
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
            {looksLikeTitle(t.term) && <TitleLabel />}
            <Input className="min-w-0 flex-1 basis-48" aria-label={W.safeLabel(t.term)} value={t.safe_phrase} maxLength={160} onChange={(e) => onChange(values.map((x, j) => (j === i ? { ...x, safe_phrase: e.target.value } : x)))} />
            <Tooltip text={W.remove(t.term)}><button type="button" aria-label={W.remove(t.term)} onClick={() => onChange(values.filter((_, j) => j !== i))} className="inline-flex size-8 shrink-0 items-center justify-center rounded-full text-ink-2 hover:bg-surface-2 pointer-coarse:size-11">
              <X className="size-4" aria-hidden />
            </button></Tooltip>
          </li>
        ))}
      </ul>
      <AddTerm values={values} onChange={onChange} />
    </fieldset>
  );
}
