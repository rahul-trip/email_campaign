import { useState } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { count } from "../../mode/dictionary";
import { useMode } from "../../mode/ModeContext";
import { useToast } from "../../ui/overlay";
import { problemText } from "./act";
import { useRefreshAll } from "./data";

type Done = Schemas["ArchiveManyOut"];

const send = (ids: string[], archive: boolean): Promise<Done> =>
  ok(client.POST(archive ? "/api/companies/archive" : "/api/companies/unarchive", { body: { company_ids: ids } }));

/**
 * Archive or restore records, with Undo. The server counts what it changed and what it skipped
 * (gone, or already that way), and the toast says both. `name` is given for a single record.
 */
export function useArchive() {
  const { words } = useMode();
  const toast = useToast();
  const refresh = useRefreshAll();
  const [busy, setBusy] = useState<string[]>([]);

  const said = (r: Done, archive: boolean, name?: string) => {
    const verb = archive ? "Archived" : "Restored";
    if (!r.changed) return `Nothing changed: already ${verb.toLowerCase()} or no longer here.`;
    const what = name && r.changed === 1 ? name : count(r.changed, words.record.toLowerCase(), words.records.toLowerCase());
    return `${verb} ${what}.${r.skipped ? ` ${r.skipped} skipped: already ${verb.toLowerCase()} or gone.` : ""}`;
  };
  const failed = (e: unknown) => {
    refresh();
    toast({ tone: "error", message: problemText(e) });
  };

  const run = async (ids: string[], archive: boolean, name?: string): Promise<boolean> => {
    setBusy(ids);
    try {
      const result = await send(ids, archive);
      refresh();
      toast({
        message: said(result, archive, name),
        undo: result.changed
          ? () =>
              void send(ids, !archive).then((back) => {
                refresh();
                toast({ message: said(back, !archive, name) });
              }, failed)
          : undefined,
      });
      return true;
    } catch (e) {
      failed(e);
      return false;
    } finally {
      setBusy([]);
    }
  };
  return { run, busy };
}
