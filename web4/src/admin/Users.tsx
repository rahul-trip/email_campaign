import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, Search, X } from "lucide-react";
import { useEffect, useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { Button, Empty, PageHeader } from "../ui/core";
import { ChipToggle, Field, Input } from "../ui/form";
import { cx } from "../lib/cx";
import { DICTIONARY } from "../mode/dictionary";
import { ConfirmDialog } from "../ui/overlay";
import { Gate, KindBadge, Pill, Problem, READ_ONLY, Section, SortTh, Table, Td, Th, When, useSort, useStaff } from "./kit";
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

type User = Schemas["AdminUserOut"];
type GroupKey = "stuck" | "never" | "staff" | "active" | "disabled";
const DAY = 86_400_000;
const lastSeen = (u: User) => (u.last_login_at ? new Date(u.last_login_at).getTime() : 0);

/** The groups in the order staff should look at them. */
const GROUPS: { key: GroupKey; title: string; hint: string; tone: "error" | "attention" | "good" | "muted"; order: (a: User, b: User) => number; folded?: boolean }[] = [
  { key: "stuck", title: "No workspace", hint: "Signed up but in no workspace: help them start one or join one.", tone: "attention", order: (a, b) => lastSeen(b) - lastSeen(a) },
  { key: "never", title: "Never signed in", hint: "Has an account but has not signed in yet.", tone: "attention", order: (a, b) => a.email.localeCompare(b.email) },
  { key: "staff", title: "Platform staff", hint: "Can open this console.", tone: "muted", order: (a, b) => (a.platform_role ?? "").localeCompare(b.platform_role ?? "") || a.email.localeCompare(b.email) },
  { key: "active", title: "Active", hint: "Most recently signed in first.", tone: "good", order: (a, b) => lastSeen(b) - lastSeen(a) },
  { key: "disabled", title: "Disabled", hint: "Cannot sign in until enabled.", tone: "error", order: (a, b) => a.email.localeCompare(b.email), folded: true },
];

function groupOf(u: User): GroupKey {
  if (u.status !== "active") return "disabled";
  if (u.platform_role) return "staff";
  if (u.workspaces.length === 0) return "stuck";
  return u.last_login_at ? "active" : "never";
}

/** One click each, combined with "and"; each shows how many it would leave. */
const QUICK: { key: string; label: string; test: (u: User) => boolean }[] = [
  { key: "job", label: DICTIONARY.job.name, test: (u) => (u.workspace_kinds ?? []).includes("job_seeker") },
  { key: "seller", label: DICTIONARY.customer.name, test: (u) => (u.workspace_kinds ?? []).includes("seller") },
  { key: "quiet", label: "Quiet 30+ days", test: (u) => u.status === "active" && Date.now() - lastSeen(u) > 30 * DAY },
  { key: "staff", label: "Platform staff", test: (u) => Boolean(u.platform_role) },
];

export function UsersPage() {
  const { me, isSuper } = useStaff();
  const queryClient = useQueryClient();
  const [q, setQ] = useParam("q");
  const [text, setText] = useState(q);
  const [show, setShow] = useParam("show");
  const [opened, setOpened] = useState<Partial<Record<GroupKey, boolean>>>({});
  // The search answers as you type; the address follows a moment later so a link keeps it.
  useEffect(() => setText(q), [q]);
  useEffect(() => {
    if (text === q) return;
    const t = window.setTimeout(() => setQ(text), 300);
    return () => window.clearTimeout(t);
  }, [text]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = e.target instanceof HTMLElement && (e.target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(e.target.tagName));
      if (e.key === "/" && !typing && !e.metaKey && !e.ctrlKey) {
        e.preventDefault();
        document.querySelector<HTMLInputElement>("input[data-user-search]")?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const sorter = useSort<Schemas["AdminUserOut"]>({ person: (u) => (u.name || u.email).toLowerCase(), workspaces: (u) => u.workspaces.length, role: (u) => u.platform_role ?? "", last: (u) => (u.last_login_at ? new Date(u.last_login_at).getTime() : 0), status: (u) => u.status });
  const [asking, setAsking] = useState<Asking | null>(null);
  const users = useQuery({ queryKey: ["admin", "users", "all"], queryFn: () => ok(client.GET("/api/admin/users", { params: { query: {} } })) });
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
  const picked = show ? show.split(",").filter((k) => QUICK.some((f) => f.key === k)) : [];
  const toggle = (key: string) => setShow((picked.includes(key) ? picked.filter((k) => k !== key) : [...picked, key]).join(","));
  const needle = text.trim().toLowerCase();
  const base = (users.data ?? []).filter((u) => !needle || `${u.name} ${u.email} ${u.workspaces.join(" ")}`.toLowerCase().includes(needle));
  const passes = (u: User, keys: string[]) => keys.every((k) => QUICK.find((f) => f.key === k)!.test(u));
  const shown = base.filter((u) => passes(u, picked));
  const filtered = Boolean(needle || picked.length);
  const total = users.data?.length ?? 0;
  const clear = () => {
    setText("");
    setQ("");
    setShow("");
  };
  return (
    <>
      <PageHeader title="Users" subtitle="Everyone with an account. Disabling signs them out everywhere at once." />
      <InviteToOutbound />
      <div className="card mb-4 space-y-3 p-3">
        <Field label="Search users">
          {(p) => (
            <div className="relative">
              <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" aria-hidden />
              <Input {...p} data-user-search type="search" value={text} placeholder="Name, email or workspace" title="Press / to search from anywhere on the page" className="pr-9 pl-9" onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === "Escape" && setText("")} />
              <kbd aria-hidden className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 rounded border border-line bg-surface-2 px-1.5 font-mono text-label text-muted">/</kbd>
            </div>
          )}
        </Field>
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Show only">
          <span className="text-small text-muted">Show only</span>
          {QUICK.map((f) => {
            const on = picked.includes(f.key);
            const count = base.filter((u) => passes(u, on ? picked : [...picked, f.key])).length;
            return (
              <ChipToggle key={f.key} picked={on} disabled={!on && count === 0} onToggle={() => toggle(f.key)}>
                {f.label} <span className="tnum text-muted">{count}</span>
              </ChipToggle>
            );
          })}
          <span role="status" className="ml-auto text-small text-muted">
            {users.data && (filtered ? `${shown.length} of ${total}` : `${total} ${total === 1 ? "person" : "people"}`)}
          </span>
          {filtered && (
            <Button variant="tertiary" size="sm" onClick={clear}>
              <X className="size-4" aria-hidden /> Clear all
            </Button>
          )}
        </div>
      </div>
      <Problem error={enable.error ?? signOut.error} className="mb-3" />
      {!isSuper && <p id="super-only" className="mb-3 text-small text-muted">{READ_ONLY}. Delete and role changes are off for you.</p>}
      <Gate query={users} rows={5}>
        {() =>
          shown.length === 0 ? (
            <Empty title="No one matches" action={filtered ? <Button variant="secondary" onClick={clear}>Clear all</Button> : undefined} />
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
              {GROUPS.map((g) => {
                const members = shown.filter((u) => groupOf(u) === g.key);
                if (members.length === 0) return null;
                // A search or filter opens a folded group: what was asked for is never hidden.
                const open = opened[g.key] ?? (!g.folded || filtered);
                const ordered = sorter.sort ? sorter.apply(members) : [...members].sort(g.order);
                return (
              <tbody key={g.key} aria-label={g.title}>
                <tr className="bg-surface-2">
                  <th scope="rowgroup" colSpan={6} className="border-b border-line px-3 py-2 text-left font-normal">
                    <button type="button" aria-expanded={open} onClick={() => setOpened({ ...opened, [g.key]: !open })} className="flex w-full flex-wrap items-center gap-x-2 gap-y-0.5 rounded-lg text-left">
                      <ChevronDown className={cx("size-4 shrink-0 text-muted transition-transform duration-150", !open && "-rotate-90")} aria-hidden />
                      <Pill tone={g.tone}>{g.title}</Pill>
                      <span className="tnum text-small font-semibold text-ink">{members.length}</span>
                      <span className="text-small text-muted">{g.hint}</span>
                    </button>
                  </th>
                </tr>
                {open && ordered.map((u) => {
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
                      <Td label="Last signed in" className="whitespace-nowrap text-muted"><When iso={u.last_login_at} time /></Td>
                      <Td label="Status">{u.status === "active" ? <Pill tone="good">Active</Pill> : <Pill tone="error">Disabled</Pill>}</Td>
                      <Td className="text-right whitespace-nowrap max-sm:justify-end">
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
                );
              })}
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
