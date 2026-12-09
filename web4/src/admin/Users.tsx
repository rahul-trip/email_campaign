import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { Button, Empty, PageHeader } from "../ui/core";
import { Field, Input } from "../ui/form";
import { ConfirmDialog } from "../ui/overlay";
import { Gate, KindBadge, Pill, Problem, READ_ONLY, SearchField, Section, SortTh, Table, Td, Th, When, useSort, useStaff } from "./kit";
import { useParam } from "./nav";

type Role = "admin" | "superadmin" | null;
type Asking = { id: string; email: string; to: "disable" | "delete" } | { id: string; email: string; to: "role"; role: Role };

const ROLE_WORD = { admin: "Admin", superadmin: "Superadmin" } as const;

/** Invite someone to Outbound itself. They make a workspace or ask to join one after signing up. */
function InviteToOutbound() {
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [withdrawing, setWithdrawing] = useState<{ id: string; email: string } | null>(null);
  const pending = useQuery({ queryKey: ["admin", "invitations"], queryFn: () => ok(client.GET("/api/admin/invitations")) });
  const set = (data: unknown) => queryClient.setQueryData(["admin", "invitations"], data);
  const invite = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/invitations", { body: { email: email.trim() } })),
    onSuccess: (data) => {
      set(data);
      setEmail("");
    },
  });
  const revoke = useMutation({
    mutationFn: (id: string) => ok(client.DELETE("/api/admin/invitations/{invitation_id}", { params: { path: { invitation_id: id } } })),
    onSuccess: (data) => {
      set(data);
      setWithdrawing(null);
    },
  });
  return (
    <Section title="Invite someone to Outbound" subtitle="They get an email with a link that works once, for 7 days. After setting a password they start their own workspace or ask to join one with its code." className="mb-4">
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          invite.mutate();
        }}
      >
        <Field label="Email" className="min-w-60 flex-1">{(p) => <Input {...p} type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@company.example" />}</Field>
        <Button type="submit" variant="primary" busy={invite.isPending} disabled={!email.includes("@")}>Send invitation</Button>
      </form>
      <Problem error={invite.error} className="mt-2" />
      {(pending.data ?? []).length > 0 && (
        <ul className="mt-3 divide-y divide-line rounded-xl border border-line text-body">
          {pending.data!.map((i) => (
            <li key={i.id} className="flex items-center justify-between gap-3 px-3 py-2">
              <span>{i.email}</span>
              <Button variant="secondary" size="sm" onClick={() => setWithdrawing({ id: i.id, email: i.email })}>Withdraw</Button>
            </li>
          ))}
        </ul>
      )}
      <ConfirmDialog open={Boolean(withdrawing)} title={`Withdraw the invitation to ${withdrawing?.email ?? ""}?`} confirmLabel="Withdraw" danger busy={revoke.isPending} onCancel={() => setWithdrawing(null)} onConfirm={() => withdrawing && revoke.mutate(withdrawing.id)}>
        The link stops working. You can invite them again.
        <Problem error={revoke.error} className="mt-2" />
      </ConfirmDialog>
    </Section>
  );
}

export function UsersPage() {
  const { me, isSuper } = useStaff();
  const queryClient = useQueryClient();
  const [q, setQ] = useParam("q");
  const sorter = useSort<Schemas["AdminUserOut"]>({ person: (u) => (u.name || u.email).toLowerCase(), workspaces: (u) => u.workspaces.length, role: (u) => u.platform_role ?? "", last: (u) => (u.last_login_at ? new Date(u.last_login_at).getTime() : 0), status: (u) => u.status });
  const [asking, setAsking] = useState<Asking | null>(null);
  const users = useQuery({ queryKey: ["admin", "users", q], queryFn: () => ok(client.GET("/api/admin/users", { params: { query: { q: q || undefined } } })) });
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
  const path = (id: string) => ({ params: { path: { user_id: id } } });
  const closeAnd = () => {
    setAsking(null);
    refresh();
  };
  const enable = useMutation({ mutationFn: (id: string) => ok(client.POST("/api/admin/users/{user_id}/enable", path(id))), onSuccess: refresh });
  const disable = useMutation({ mutationFn: (id: string) => ok(client.POST("/api/admin/users/{user_id}/disable", path(id))), onSuccess: closeAnd });
  const remove = useMutation({ mutationFn: (id: string) => ok(client.DELETE("/api/admin/users/{user_id}", path(id))), onSuccess: closeAnd });
  const signOut = useMutation({ mutationFn: (id: string) => ok(client.POST("/api/admin/users/{user_id}/sign-out", path(id))), onSuccess: refresh });
  const role = useMutation({
    mutationFn: (v: { id: string; role: Role }) => client.PUT("/api/admin/users/{user_id}/platform-role", { ...path(v.id), body: { role: v.role } }).then((r) => (r.response.ok ? true : Promise.reject(new Error("That role change was refused: there must be at least one superadmin, and only a superadmin may change roles.")))),
    onSuccess: closeAnd,
  });
  const email = asking?.email ?? "";
  return (
    <>
      <PageHeader title="Users" subtitle="Everyone with an account. Disabling signs them out everywhere at once." />
      <InviteToOutbound />
      <SearchField label="Search users" className="mb-4 w-72" placeholder="Name or email" />
      <Problem error={enable.error ?? signOut.error} className="mb-3" />
      {!isSuper && <p id="super-only" className="mb-3 text-small text-muted">{READ_ONLY}. Delete and role changes are off for you.</p>}
      <Gate query={users} rows={5}>
        {(all) =>
          all.length === 0 ? (
            <Empty title="No one matches" action={q ? <Button variant="secondary" onClick={() => setQ("")}>Clear the search</Button> : undefined} />
          ) : (
            <Table>
              <thead>
                <tr>
                  <SortTh id="person" label="Person" s={sorter} />
                  <SortTh id="workspaces" label="Workspaces" s={sorter} />
                  <SortTh id="role" label="Platform role" s={sorter} />
                  <SortTh id="last" label="Last signed in" s={sorter} />
                  <SortTh id="status" label="Status" s={sorter} />
                  <Th><span className="sr-only">Actions</span></Th>
                </tr>
              </thead>
              <tbody>
                {sorter.apply(all).map((u) => {
                  const self = u.id === me?.user.id;
                  return (
                    <tr key={u.id}>
                      <Td label="Person">
                        <span className="font-medium">{u.name || u.email}</span>
                        {u.name && <span className="block text-label text-muted">{u.email}</span>}
                      </Td>
                      <Td label="Workspaces" className="text-small">
                        {u.workspaces.length === 0 ? (
                          <span className="text-muted">None</span>
                        ) : (
                          <span className="flex flex-wrap items-center gap-1.5">
                            {[...new Set(u.workspace_kinds ?? [])].map((k) => <KindBadge key={k} kind={k} />)}
                            {u.workspaces.join(", ")}
                          </span>
                        )}
                      </Td>
                      <Td label="Platform role">
                        {isSuper && !self ? (
                          <select
                            aria-label={`Platform role of ${u.email}`}
                            value={u.platform_role ?? ""}
                            onChange={(e) => setAsking({ id: u.id, email: u.email, to: "role", role: (e.target.value || null) as Role })}
                            className="min-h-9 rounded-control border border-line-strong bg-surface px-2 text-body text-ink hover:border-ink-2"
                          >
                            <option value="">None</option>
                            <option value="admin">Admin</option>
                            <option value="superadmin">Superadmin</option>
                          </select>
                        ) : (
                          <span title={isSuper ? undefined : READ_ONLY}>{u.platform_role ? ROLE_WORD[u.platform_role] : "None"}</span>
                        )}
                      </Td>
                      <Td label="Last signed in" className="text-muted"><When iso={u.last_login_at} time /></Td>
                      <Td label="Status">{u.status === "active" ? <Pill tone="good">Active</Pill> : <Pill tone="error">Disabled</Pill>}</Td>
                      <Td className="text-right whitespace-nowrap">
                        <Button variant="tertiary" size="sm" busy={signOut.isPending && signOut.variables === u.id} onClick={() => signOut.mutate(u.id)}>Sign out everywhere</Button>
                        {u.status === "active" ? (
                          !self && <Button variant="tertiary" size="sm" onClick={() => setAsking({ id: u.id, email: u.email, to: "disable" })}>Disable</Button>
                        ) : (
                          <Button variant="secondary" size="sm" busy={enable.isPending && enable.variables === u.id} onClick={() => enable.mutate(u.id)}>Enable</Button>
                        )}
                        {!self && (
                          <>
                            <Button variant="tertiary" size="sm" disabled={!isSuper} title={isSuper ? undefined : READ_ONLY} aria-describedby={isSuper ? undefined : "super-only"} onClick={() => setAsking({ id: u.id, email: u.email, to: "delete" })}>
                              <span className="text-error">Delete</span>
                            </Button>
                          </>
                        )}
                      </Td>
                    </tr>
                  );
                })}
              </tbody>
            </Table>
          )
        }
      </Gate>
      <ConfirmDialog open={asking?.to === "delete"} title={`Delete ${email}?`} confirmLabel="Delete" danger busy={remove.isPending} onCancel={() => { setAsking(null); remove.reset(); }} onConfirm={() => asking && remove.mutate(asking.id)}>
        Their account is erased for good and their mailboxes are disconnected. A workspace where they are the only person is suspended. This cannot be undone; to stop someone signing in for now, disable them instead.
        <Problem error={remove.error} className="mt-2" />
      </ConfirmDialog>
      <ConfirmDialog open={asking?.to === "disable"} title={`Disable ${email}?`} confirmLabel="Disable" danger busy={disable.isPending} onCancel={() => { setAsking(null); disable.reset(); }} onConfirm={() => asking && disable.mutate(asking.id)}>
        They are signed out everywhere now and cannot sign in until you enable the account again.
        <Problem error={disable.error} className="mt-2" />
      </ConfirmDialog>
      <ConfirmDialog
        open={asking?.to === "role"}
        title={`Change the platform role of ${email}?`}
        confirmLabel="Change role"
        danger
        busy={role.isPending}
        onCancel={() => { setAsking(null); role.reset(); }}
        onConfirm={() => asking?.to === "role" && role.mutate({ id: asking.id, role: asking.role })}
      >
        {asking?.to === "role" && (asking.role ? `They become ${ROLE_WORD[asking.role]} on the platform.` : "They lose all platform access.")}
        <Problem error={role.error} className="mt-2" />
      </ConfirmDialog>
    </>
  );
}
