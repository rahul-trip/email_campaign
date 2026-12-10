import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { client, ok } from "../api/client";
import { Button } from "../ui/core";
import { Problem, Section, When } from "./kit";

const KINDS = [
  ["emails", "verified addresses"],
  ["profiles", "LinkedIn profiles"],
  ["companies", "companies researched"],
  ["candidates", "companies discovered"],
  ["answers", "vendor answers"],
] as const;

/** Copy what customers already hold into the shared directory (ADR 0056): every customer, or
 * the one given. The worker runs it on its next directory pass, a minute or two later. */
export function DirectorySync({ workspaceId, disabled = false }: { workspaceId?: string; disabled?: boolean }) {
  const queryClient = useQueryClient();
  const key = ["admin", "directory", "sync"];
  const status = useQuery({
    queryKey: key,
    queryFn: () => ok(client.GET("/api/admin/directory/sync")),
    refetchInterval: (q) => (q.state.data?.pending.length ? 5_000 : false),
  });
  const ask = useMutation({
    mutationFn: (full: boolean) => ok(client.POST("/api/admin/directory/sync", { body: { workspace_id: workspaceId ?? null, full } })),
    onSuccess: (data) => queryClient.setQueryData(key, data),
  });
  const data = status.data;
  const waiting = data?.pending.some((r) => r.workspace_id === (workspaceId ?? null) || r.workspace_id === null) ?? false;
  const last = data?.last && (workspaceId === undefined || data.last.workspace_id === workspaceId || data.last.workspace_id === null) ? data.last : null;
  const scope = workspaceId ? "this customer" : "every customer";
  return (
    <Section
      title="Sync to the directory"
      subtitle={`Copy what ${scope} already holds into the shared directory: verified addresses, LinkedIn profiles, company facts, discovered companies and stored vendor answers. A repeat copies only what changed.`}
      actions={
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" disabled={disabled || waiting} busy={ask.isPending && ask.variables === false} onClick={() => ask.mutate(false)}>
            Sync new data
          </Button>
          <Button variant="tertiary" disabled={disabled || waiting} busy={ask.isPending && ask.variables === true} onClick={() => ask.mutate(true)}>
            Sync everything again
          </Button>
        </div>
      }
    >
      <Problem error={ask.error ?? status.error} className="mb-2" />
      {waiting && <p className="text-small text-muted" role="status">Waiting for the worker. This usually takes a minute or two.</p>}
      {!waiting && !last && <p className="text-small text-muted">No sync has run yet.</p>}
      {!waiting && last && (
        <div className="text-small" role="status">
          <p className="text-muted">
            Last sync <When iso={last.finished_at} time />, {last.workspace_id ? "one customer" : `${last.workspaces} customers`}
            {last.full ? ", everything" : ", new data only"}:
          </p>
          <ul className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
            {KINDS.map(([k, label]) => (
              <li key={k}>
                <span className="font-semibold text-ink">{last[k]}</span> {label}
              </li>
            ))}
          </ul>
          {last.failed > 0 && <p className="mt-1 text-error">{last.failed} customer(s) could not be synced. Try again; the log names them.</p>}
        </div>
      )}
    </Section>
  );
}
