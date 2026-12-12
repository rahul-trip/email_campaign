/** Settings → People & roles: who works in this workspace, invitations and join requests. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { client, ok, type Schemas } from "../../api/client";
import { useCurrent } from "../../app/session";
import { ago } from "../../lib/format";
import { useSay, useWhen } from "../../lib/words";
import { Block, Button, ErrorState } from "../../ui/core";
import { Field, Input, Select } from "../../ui/form";
import { ConfirmDialog, useToast } from "../../ui/overlay";
import { CopyBox, Panel, Problem, ReadOnly, Rows, useAdmin } from "./parts";

type Role = "admin" | "member";
type TeamOut = Schemas["TeamOut"];
type Member = TeamOut["members"][number];
type Ask =
  | { kind: "role"; userId: string; name: string; next: Role }
  | { kind: "remove"; userId: string; name: string; you: boolean }
  | { kind: "withdraw"; id: string; email: string }
  | { kind: "code" };

export function TeamTab() {
  const admin = useAdmin();
  const say = useSay();
  const when = useWhen();
  const toast = useToast();
  const queryClient = useQueryClient();
  const { me } = useCurrent();
  const team = useQuery({
    queryKey: ["team"],
    queryFn: () => ok(client.GET("/api/team")),
  });
  const [ask, setAsk] = useState<Ask | null>(null);
  const [roles, setRoles] = useState<{ [id: string]: Role }>({});
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<Role>("member");
  const update = (data: TeamOut) => {
    queryClient.setQueryData(["team"], data);
    void queryClient.invalidateQueries({ queryKey: ["notifications"] });
  };
  const fail = (e: unknown) =>
    toast({
      tone: "error",
      message: e instanceof Error ? e.message : "That did not work. Try again.",
    });
  const invite = useMutation({
    mutationFn: () =>
      ok(
        client.POST("/api/team/invitations", {
          body: { email: email.trim(), role },
        }),
      ),
    onSuccess: (data) => {
      update(data);
      setEmail("");
      toast({ message: "Invitation sent." });
    },
  });
  const change = useMutation({
    mutationFn: ({ userId, next }: { userId: string; next: Role }) =>
      ok(
        client.PATCH("/api/team/members/{user_id}", {
          params: { path: { user_id: userId } },
          body: { role: next },
        }),
      ),
    onSuccess: (data) => {
      update(data);
      setAsk(null);
    },
  });
  const remove = useMutation({
    mutationFn: (userId: string) =>
      ok(
        client.DELETE("/api/team/members/{user_id}", {
          params: { path: { user_id: userId } },
        }),
      ),
    onSuccess: (data, userId) => {
      update(data);
      setAsk(null);
      if (userId === me.user.id) window.location.assign("/");
    },
  });
  const resend = useMutation({
    mutationFn: (id: string) =>
      ok(
        client.POST("/api/team/invitations/{invitation_id}/resend", {
          params: { path: { invitation_id: id } },
        }),
      ),
    onSuccess: (data) => {
      update(data);
      toast({ message: "A new link was sent." });
    },
    onError: fail,
  });
  const withdraw = useMutation({
    mutationFn: (id: string) =>
      ok(
        client.DELETE("/api/team/invitations/{invitation_id}", {
          params: { path: { invitation_id: id } },
        }),
      ),
    onSuccess: (data) => {
      update(data);
      setAsk(null);
    },
  });
  const approve = useMutation({
    mutationFn: (id: string) =>
      ok(
        client.POST("/api/team/join-requests/{request_id}/approve", {
          params: { path: { request_id: id } },
          body: { role: roles[id] ?? "member" },
        }),
      ),
    onSuccess: update,
    onError: fail,
  });
  const reject = useMutation({
    mutationFn: (id: string) =>
      ok(
        client.POST("/api/team/join-requests/{request_id}/reject", {
          params: { path: { request_id: id } },
        }),
      ),
    onSuccess: update,
    onError: fail,
  });
  const renew = useMutation({
    mutationFn: () => ok(client.POST("/api/team/join-code")),
    onSuccess: ({ join_code }) => {
      if (team.data) update({ ...team.data, join_code });
      setAsk(null);
    },
  });

  if (team.isError) return <ErrorState onRetry={() => void team.refetch()} />;
  if (!team.data)
    return (
      <div className="space-y-4">
        {!admin && <ReadOnly what="invite people and change roles" />}
        <Block className="h-28" />
        <Block className="h-64" />
      </div>
    );
  const data = team.data;
  // Everyone in the workspace (and staff looking in) may read who is here; only admins change it.
  if (!admin)
    return (
      <>
        <ReadOnly what="invite people and change roles" />
        <Panel
          title="People"
          subtitle={`${data.members.length} ${data.members.length === 1 ? "person" : "people"} in this workspace.`}
        >
          {data.members.length === 0 ? (
            <p className="text-body text-muted">Nobody is listed yet.</p>
          ) : (
            <Rows>
              {data.members.map((m) => (
                <li
                  key={m.user_id}
                  className="flex flex-wrap items-center gap-3 px-4 py-3"
                >
                  <Person member={m} you={m.user_id === me.user.id} />
                  <span className="rounded-full border border-line-strong px-2 text-label font-semibold text-ink-2">
                    {m.role === "admin" ? "Admin" : "Member"}
                  </span>
                </li>
              ))}
            </Rows>
          )}
        </Panel>
      </>
    );
  const label = (n: string) => n;
  const pending =
    ask?.kind === "role"
      ? change
      : ask?.kind === "remove"
        ? remove
        : ask?.kind === "withdraw"
          ? withdraw
          : renew;
  const confirm = () => {
    if (!ask) return;
    if (ask.kind === "role")
      change.mutate({ userId: ask.userId, next: ask.next });
    else if (ask.kind === "remove") remove.mutate(ask.userId);
    else if (ask.kind === "withdraw") withdraw.mutate(ask.id);
    else renew.mutate();
  };
  return (
    <>
      <Panel
        title="People"
        subtitle={`${data.members.length} ${data.members.length === 1 ? "person" : "people"}. A workspace always keeps at least one admin.`}
      >
        <Rows>
          {data.members.map((m) => {
            const you = m.user_id === me.user.id;
            const name = m.name || m.email;
            const soleAdmin = you && m.role === "admin" && data.members.filter((x) => x.role === "admin").length === 1;
            return (
              <li
                key={m.user_id}
                className="flex flex-wrap items-center gap-3 px-4 py-3"
              >
                <Person member={m} you={you} />
                <Select
                  aria-label={`Role of ${name}`}
                  value={m.role}
                  className="w-32"
                  disabled={soleAdmin}
                  title={soleAdmin ? "You are the only admin. Make someone else admin first." : undefined}
                  onChange={(e) =>
                    setAsk({
                      kind: "role",
                      userId: m.user_id,
                      name,
                      next: e.target.value as Role,
                    })
                  }
                >
                  <option value="member">Member</option>
                  <option value="admin">Admin</option>
                </Select>
                <Button
                  variant="danger"
                  size="sm"
                  disabled={soleAdmin}
                  title={soleAdmin ? "You are the only admin. Make someone else admin first." : undefined}
                  onClick={() =>
                    setAsk({ kind: "remove", userId: m.user_id, name, you })
                  }
                >
                  {you ? "Leave" : "Remove"}
                </Button>
              </li>
            );
          })}
        </Rows>
        <Problem error={resend.error} className="mt-3" />
      </Panel>

      <Panel
        title="Invite someone"
        subtitle="They get an email with a link that works once, for 7 days, to choose a password and join."
      >
        <form
          className="flex flex-wrap items-start gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            invite.mutate();
          }}
        >
          <Field label="Email" className="min-w-60 flex-1">
            {(p) => (
              <Input
                {...p}
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder={say("name@yourcompany.com", "name@example.com")}
              />
            )}
          </Field>
          <Field
            label="Role"
            hint={
              role === "admin"
                ? "Everything, including people, billing and settings"
                : say(
                    "Day-to-day work: accounts, searches, approving, campaigns",
                    "Day-to-day work: companies, searches, notes, job search",
                  )
            }
          >
            {(p) => (
              <Select
                {...p}
                value={role}
                onChange={(e) => setRole(e.target.value as Role)}
              >
                <option value="member">Member</option>
                <option value="admin">Admin</option>
              </Select>
            )}
          </Field>
          <div className="pt-6">
            <Button
              type="submit"
              variant="primary"
              busy={invite.isPending}
              disabled={!email.includes("@")}
            >
              Send invitation
            </Button>
          </div>
        </form>
        <Problem error={invite.error} className="mt-3" />
        {data.invitations.length > 0 && (
          <div className="mt-4">
            <h3 className="mb-2 text-body font-semibold text-ink">
              Waiting to join
            </h3>
            <Rows>
              {data.invitations.map((i) => (
                <li
                  key={i.id}
                  className="flex flex-wrap items-center gap-3 px-4 py-2"
                >
                  <div className="min-w-0 flex-1 basis-48">
                    <div className="text-body text-ink">{i.email}</div>
                    <div className="text-small text-muted">
                      {label(i.role === "admin" ? "Admin" : "Member")} · link
                      works until {when(i.expires_at)}
                    </div>
                  </div>
                  <Button
                    variant="tertiary"
                    size="sm"
                    busy={resend.isPending && resend.variables === i.id}
                    onClick={() => resend.mutate(i.id)}
                  >
                    Send again
                  </Button>
                  <Button
                    variant="danger"
                    size="sm"
                    onClick={() =>
                      setAsk({ kind: "withdraw", id: i.id, email: i.email })
                    }
                  >
                    Withdraw
                  </Button>
                </li>
              ))}
            </Rows>
          </div>
        )}
      </Panel>

      <Panel
        title="Join requests"
        subtitle="Someone with an account asks to join with this workspace's code. You decide, and choose their role."
      >
        <div className="mb-4">
          <div className="mb-1 text-small font-semibold text-ink-2">
            Join code
          </div>
          <div className="flex flex-wrap items-start gap-2">
            <div className="min-w-48 max-w-xs flex-1">
              <CopyBox
                text={data.join_code ?? "No code yet"}
                label="Join code"
              />
            </div>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setAsk({ kind: "code" })}
            >
              Make a new code
            </Button>
          </div>
        </div>
        <Problem error={approve.error ?? reject.error} className="mb-3" />
        {data.requests.length === 0 ? (
          <p className="text-body text-muted">No one is waiting.</p>
        ) : (
          <Rows>
            {data.requests.map((r) => (
              <li
                key={r.id}
                className="flex flex-wrap items-center gap-3 px-4 py-3"
              >
                <div className="min-w-0 flex-1 basis-48">
                  <div className="text-body font-semibold text-ink">
                    {r.name || r.email}
                  </div>
                  <div className="text-small text-muted">
                    {r.name && <>{r.email} · </>}asked {ago(r.requested_at)}
                  </div>
                </div>
                <Select
                  aria-label={`Role for ${r.email}`}
                  className="w-32"
                  value={roles[r.id] ?? "member"}
                  onChange={(e) =>
                    setRoles({ ...roles, [r.id]: e.target.value as Role })
                  }
                >
                  <option value="member">Member</option>
                  <option value="admin">Admin</option>
                </Select>
                <Button
                  variant="primary"
                  size="sm"
                  busy={approve.isPending && approve.variables === r.id}
                  onClick={() => approve.mutate(r.id)}
                >
                  Approve
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  busy={reject.isPending && reject.variables === r.id}
                  onClick={() => reject.mutate(r.id)}
                >
                  Reject
                </Button>
              </li>
            ))}
          </Rows>
        )}
      </Panel>

      <ConfirmDialog
        open={ask !== null}
        danger={ask?.kind !== "role"}
        title={
          ask?.kind === "role"
            ? `Make ${ask.name} ${ask.next === "admin" ? "an admin" : "a member"}?`
            : ask?.kind === "remove"
              ? ask.you
                ? "Leave this workspace?"
                : `Remove ${ask.name}?`
              : ask?.kind === "withdraw"
                ? `Withdraw the invitation to ${ask.email}?`
                : "Make a new join code?"
        }
        confirmLabel={
          ask?.kind === "role"
            ? "Change role"
            : ask?.kind === "remove"
              ? ask.you
                ? "Leave"
                : "Remove"
              : ask?.kind === "withdraw"
                ? "Withdraw"
                : "Make a new code"
        }
        busy={pending.isPending}
        onCancel={() => setAsk(null)}
        onConfirm={confirm}
      >
        {ask?.kind === "role" &&
          (ask.next === "admin"
            ? "An admin can change everything here: people, billing, settings and connected apps."
            : "They lose the admin controls and keep day-to-day work.")}
        {ask?.kind === "remove" && (
          <>
            They lose access at once. Their{" "}
            {say("companies and approvals", "companies and notes")} and history
            stay. They can be invited again later.
          </>
        )}
        {ask?.kind === "withdraw" &&
          "The link in the invitation stops working."}
        {ask?.kind === "code" &&
          "The old code stops working at once. Requests already waiting stay."}
        <Problem error={pending.error} className="mt-3" />
      </ConfirmDialog>
    </>
  );
}

/** A person's name (or address), with their address and when they last signed in under it. */
function Person({ member: m, you }: { member: Member; you: boolean }) {
  const when = useWhen();
  return (
    <div className="flex min-w-0 flex-1 basis-48 items-center gap-3">
      <span
        aria-hidden
        className="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary-soft text-label font-semibold text-ink"
      >
        {(m.name || m.email)
          .split(/[\s@.]+/)
          .filter(Boolean)
          .slice(0, 2)
          .map((w) => w[0]!.toUpperCase())
          .join("")}
      </span>
      <div className="min-w-0">
        <div className="text-body font-semibold text-ink">
          {m.name || m.email}
          {you && (
            <span className="ml-1 text-small font-normal text-muted">
              (you)
            </span>
          )}
        </div>
        <div className="text-small text-muted">
          {m.name && <>{m.email} · </>}
          {m.last_login_at ? (
            <span title={when(m.last_login_at)}>
              signed in {ago(m.last_login_at)}
            </span>
          ) : (
            "never signed in"
          )}
        </div>
      </div>
    </div>
  );
}
