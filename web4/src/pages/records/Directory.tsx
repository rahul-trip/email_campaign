import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { useMode } from "../../mode/ModeContext";
import { Button, Card } from "../../ui/core";
import { Select } from "../../ui/form";
import { useAct } from "./act";

type Contact = Schemas["ContactOut"];

const FIELDS: [string, string][] = [
  ["email", "The email address"],
  ["still_works", "They no longer work there"],
  ["title", "Their job title"],
  ["linkedin", "Their LinkedIn profile"],
  ["company_name", "The company name"],
  ["country", "The country"],
];

/** "November 2026" from the API's month ("2026-11"); anything else as given. */
const monthOf = (m: string): string => {
  const date = /^\d{4}-\d{2}$/.test(m) ? new Date(`${m}-01T00:00`) : null;
  return date && !Number.isNaN(date.getTime()) ? date.toLocaleDateString(undefined, { month: "long", year: "numeric" }) : m;
};

/**
 * Shown only when the shared directory of checked addresses supplied this record's address (or
 * you chose not to use it here): where it came from, a way to report a wrong detail, and the switch.
 */
export function DirectoryCard({ companyId, contacts, readOnly }: { companyId: string; contacts: Contact[]; readOnly: boolean }) {
  const { words } = useMode();
  const queryClient = useQueryClient();
  const { run, is } = useAct();
  const path = { params: { path: { company_id: companyId } } };
  const badge = useQuery({ queryKey: ["directory", companyId], queryFn: () => ok(client.GET("/api/companies/{company_id}/directory", path)) });
  const [reporting, setReporting] = useState(false);
  const [field, setField] = useState("email");
  const [reported, setReported] = useState(false);
  const data = badge.data;
  if (!data || !(data.in_directory || data.skipping)) return null;
  const from = contacts.find((c) => c.emails.some((e) => e.found_by?.includes("directory")))?.full_name;
  const skip = (value: boolean) => ok(client.PUT("/api/companies/{company_id}/directory/skip", { ...path, body: { skip: value } }));
  const setSkip = (value: boolean) =>
    void run("skip", () => skip(value), {
      done: value ? `The directory won't be used for this ${words.record.toLowerCase()}.` : "The directory is used again.",
      after: (r) => queryClient.setQueryData(["directory", companyId], r),
      undo: () => skip(!value).then((r) => queryClient.setQueryData(["directory", companyId], r)),
    });
  const report = async () => {
    const done = await run("report", () => ok(client.POST("/api/companies/{company_id}/directory/report", { ...path, body: { field, reason: "" } })), {
      done: "Thank you. The directory stops using this detail until the team has checked it.",
    });
    if (done) {
      setReporting(false);
      setReported(true);
    }
  };
  return (
    <Card as="section" aria-labelledby="directory" className="p-5">
      <h2 id="directory" className="mb-2 text-title font-semibold text-ink">
        Shared directory
      </h2>
      {data.in_directory ? (
        <p className="text-body text-ink-2">
          {from ? `${from}'s` : "This person's"} address came from the shared directory of checked addresses
          {data.verified_month ? `, last confirmed ${monthOf(data.verified_month)}` : ""}.
        </p>
      ) : (
        <p className="text-body text-ink-2">You chose not to use the shared directory here; addresses are found by the search services instead.</p>
      )}
      {!readOnly && data.in_directory && !reported && (
        reporting ? (
          <div className="mt-3 space-y-2">
            <Select aria-label="What is wrong" value={field} onChange={(e) => setField(e.target.value)}>
              {FIELDS.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
            <div className="flex gap-2">
              <Button size="sm" variant="secondary" busy={is("report")} onClick={() => void report()}>
                Send report
              </Button>
              <Button size="sm" variant="tertiary" onClick={() => setReporting(false)}>
                Cancel
              </Button>
            </div>
          </div>
        ) : (
          <button type="button" className="mt-3 min-h-6 text-small font-semibold text-primary hover:underline" onClick={() => setReporting(true)}>
            Report a wrong detail
          </button>
        )
      )}
      {reported && <p className="mt-3 text-small text-good">Reported. Thank you.</p>}
      {!readOnly && data.can_skip && (
        <label className="mt-4 flex items-start gap-2 border-t border-line pt-4 text-small text-ink-2">
          <input type="checkbox" className="mt-0.5 size-4 accent-primary" checked={data.skipping} disabled={is("skip")} onChange={(e) => setSkip(e.target.checked)} />
          <span>
            Don't use the directory for this {words.record.toLowerCase()}
            <span className="block text-label text-muted">The search services are used instead, which costs AI credits.</span>
          </span>
        </label>
      )}
    </Card>
  );
}
