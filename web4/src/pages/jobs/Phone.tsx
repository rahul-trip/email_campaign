/** The Jobs page's filters on a phone: one bottom sheet with a choice for each group (below `sm`). */
import { Button } from "../../ui/core";
import type { FilterGroup } from "../../ui/FilterMenu";
import { Sheet, SheetSelect } from "../../ui/phone";

export function PhoneFilterSheet({
  open,
  onClose,
  groups,
  values,
  onChange,
  onClear,
  total,
}: {
  open: boolean;
  onClose: () => void;
  groups: readonly FilterGroup[];
  values: Record<string, string | undefined>;
  onChange: (change: Record<string, string | undefined>) => void;
  onClear: () => void;
  total: number | undefined;
}) {
  const on = groups.some((g) => values[g.key]);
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
              ? "Show roles"
              : `Show ${total.toLocaleString()} ${total === 1 ? "role" : "roles"}`}
          </Button>
        </>
      }
    >
      <div className="space-y-2">
        {groups.map((g) => (
          <SheetSelect
            key={g.key}
            name={g.label}
            on={g.options.find((o) => o.value === values[g.key])?.label}
            value={values[g.key] ?? ""}
            onChange={(v) => onChange({ [g.key]: v })}
          >
            {g.options.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </SheetSelect>
        ))}
      </div>
    </Sheet>
  );
}
