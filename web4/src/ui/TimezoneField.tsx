import { zoneOptions } from "../lib/timezone";
import { Field, Select } from "./form";

/** "Your timezone": the detected or saved zone, editable from a short list. */
export function TimezoneField({ value, onChange, className }: { value: string; onChange: (zone: string) => void; className?: string }) {
  return (
    <Field label="Your timezone" hint="Only shown to you and filled in for you. It does not change who we search for." className={className}>
      {(p) => (
        <Select {...p} value={value} onChange={(e) => onChange(e.target.value)}>
          <option value="">Choose</option>
          {zoneOptions(value).map((z) => <option key={z} value={z}>{z}</option>)}
        </Select>
      )}
    </Field>
  );
}
