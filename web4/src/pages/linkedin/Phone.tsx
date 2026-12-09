/** The LinkedIn page's filters and sort on a phone: bottom sheets over the same link params (below `sm`). */
import { Button } from "../../ui/core";
import {
  Segmented,
  Sheet,
  SheetSelect,
  SwitchRow,
  type SortChoice,
} from "../../ui/phone";
import { countryLabel } from "./data";

/** What each sort key means in each direction. `first` is the key's usual order, which the link leaves out. */
export const LINKEDIN_SORTS: readonly SortChoice[] = [
  {
    value: "fit",
    label: "Best score",
    first: "Best first",
    second: "Lowest first",
  },
  {
    value: "newest",
    label: "Newest",
    first: "Newest first",
    second: "Oldest first",
  },
  { value: "company", label: "Name", first: "A to Z", second: "Z to A" },
];

export type PhoneFilterValues = {
  hot: boolean;
  fit: number | undefined;
  noEmail: boolean | undefined;
  country: string | undefined;
};

/** Filters in a sheet. A change applies at once, so the button says how many messages it shows. */
export function LinkedInFilterSheet({
  open,
  onClose,
  hotWord,
  emailWord,
  fits,
  countries,
  values,
  total,
  onChange,
  onClear,
}: {
  open: boolean;
  onClose: () => void;
  hotWord: string;
  emailWord: string;
  fits: readonly number[];
  countries: readonly { code: string; count: number }[];
  values: PhoneFilterValues;
  total: number | undefined;
  onChange: (change: Record<string, unknown>) => void;
  onClear: () => void;
}) {
  const on =
    values.hot ||
    values.fit !== undefined ||
    values.noEmail !== undefined ||
    values.country !== undefined;
  const email =
    values.noEmail === undefined ? "any" : values.noEmail ? "no" : "has";
  return (
    <Sheet
      open={open}
      title="Filters"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClear} disabled={!on}>
            Clear all
          </Button>
          <Button
            variant="primary"
            className="min-w-0 flex-1"
            onClick={onClose}
          >
            {total === undefined
              ? "Show messages"
              : `Show ${total.toLocaleString()} ${total === 1 ? "message" : "messages"}`}
          </Button>
        </>
      }
    >
      <SheetSelect
        name="Country"
        on={values.country ? countryLabel(values.country) : undefined}
        value={values.country ?? ""}
        onChange={(v) => onChange({ country: v })}
      >
        {countries.map((c) => (
          <option key={c.code} value={c.code}>
            {countryLabel(c.code)} · {c.count}
          </option>
        ))}
      </SheetSelect>
      <p className="mt-6 mb-2 text-small font-semibold text-ink-2">
        Score: N or more
      </p>
      <Segmented
        label="Score"
        value={values.fit === undefined ? "any" : String(values.fit)}
        onChange={(v) => onChange({ fit: v === "any" ? undefined : Number(v) })}
        options={[
          { value: "any", label: "Any" },
          ...fits.map((n) => ({ value: String(n), label: `${n}+` })),
        ]}
      />
      <p className="mt-6 mb-2 text-small font-semibold text-ink-2">{emailWord === "email" ? "Email" : "Address"}</p>
      <Segmented
        label="Email or address"
        value={email}
        onChange={(v) =>
          onChange({ noemail: v === "any" ? undefined : v === "no" })
        }
        options={[
          { value: "any", label: "Any" },
          { value: "has", label: `Has ${emailWord}` },
          { value: "no", label: `No ${emailWord}` },
        ]}
      />
      <div className="mt-4">
        <SwitchRow
          label={hotWord}
          on={values.hot}
          onChange={(v) => onChange({ hot: v ? true : undefined })}
        />
      </div>
    </Sheet>
  );
}
