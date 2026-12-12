/** Settings → Your account: profile and appearance, password and sessions. */
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { client, ok } from "../../api/client";
import { go, useCurrent } from "../../app/session";
import { useTheme, type Theme } from "../../lib/theme";
import { Button } from "../../ui/core";
import { Field, Input, Segmented, Switch } from "../../ui/form";
import { ConfirmDialog, useToast } from "../../ui/overlay";
import { PasswordField, passwordMeetsRule } from "../public/shared";
import { InstallApp } from "./InstallApp";
import { Panel, Problem, SettingRow } from "./parts";

const THEMES: readonly { value: Theme; label: string }[] = [
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
  { value: "system", label: "Same as my computer" },
];

export function ProfileMeTab() {
  const { me, workspace } = useCurrent();
  const [theme, setTheme] = useTheme();
  const toast = useToast();
  const [news, setNews] = useState(Boolean(me.user.marketing_opt_in));
  const marketing = useMutation({
    mutationFn: (on: boolean) => ok(client.PATCH("/api/me/marketing", { body: { marketing_opt_in: on } })),
    onMutate: (on) => setNews(on),
    onError: (_, on) => {
      setNews(!on);
      toast({ message: "We couldn't save that. Try again." });
    },
  });
  return (
    <>
      <Panel title="You" subtitle="How you appear to the people you work with.">
        <dl className="space-y-3">
          <div>
            <dt className="text-small text-muted">Name</dt>
            <dd className="text-body font-semibold text-ink">{me.user.name || "Not set"}</dd>
          </div>
          <div>
            <dt className="text-small text-muted">Signs in as</dt>
            <dd className="text-body font-semibold text-ink">{me.user.email}</dd>
          </div>
          <div>
            <dt className="text-small text-muted">Role in {workspace.name}</dt>
            <dd className="text-body font-semibold text-ink">{workspace.role === "admin" ? "Admin" : workspace.role === "member" ? "Member" : "Looking in (read only)"}</dd>
          </div>
        </dl>
      </Panel>
      <Panel title="Appearance" subtitle="Kept in this browser only.">
        <SettingRow title="Theme" hint="Light, dark, or follow your computer.">
          <Segmented label="Theme" value={theme} options={THEMES} onChange={setTheme} />
        </SettingRow>
      </Panel>
      <InstallApp />
      <Panel title="Email from us" subtitle="Separate from the emails about your account, which always come.">
        <SettingRow title="Product news and tips by email" hint="Now and then, never more than a few a month. Switch off at any time.">
          <Switch label="Product news and tips by email" checked={news} disabled={marketing.isPending} onChange={(on) => marketing.mutate(on)} />
        </SettingRow>
      </Panel>
    </>
  );
}

export function SecurityTab() {
  const { me } = useCurrent();
  const toast = useToast();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [confirmation, setConfirmation] = useState("");
  const change = useMutation({
    mutationFn: () => ok(client.POST("/api/auth/password/change", { body: { current_password: current, new_password: next } })).then(() => undefined),
    onSuccess: () => {
      setCurrent("");
      setNext("");
      toast({ message: "Password changed. Other devices are signed out." });
    },
  });
  const others = useMutation({
    mutationFn: () => ok(client.POST("/api/auth/logout-others")),
    onSuccess: (r) => toast({ message: r.signed_out === 0 ? "You were not signed in anywhere else." : `Signed out of ${r.signed_out} other ${r.signed_out === 1 ? "session" : "sessions"}.` }),
  });
  const remove = useMutation({
    mutationFn: () => ok(client.POST("/api/auth/account/delete", { body: { password: confirmation } })),
    onSuccess: () => go("/sign-in"),
  });
  return (
    <>
      <Panel title="Password" subtitle={`You sign in as ${me.user.email}.`}>
        <form
          className="max-w-md space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            change.mutate();
          }}
        >
          <Field label="Current password">{(p) => <Input {...p} type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />}</Field>
          <PasswordField label="New password" autoComplete="new-password" value={next} onChange={setNext} rules />
          <Problem error={change.error} />
          <Button type="submit" variant="primary" busy={change.isPending} disabled={!current || !passwordMeetsRule(next)} disabledReason="Enter your current password and a new one that meets the rule.">
            Change password
          </Button>
        </form>
      </Panel>
      <Panel title="Where you are signed in" subtitle="Sign out every other browser and device, for example after using a shared computer.">
        <Button variant="secondary" busy={others.isPending} onClick={() => others.mutate()}>
          Sign out everywhere else
        </Button>
        <Problem error={others.error} className="mt-3" />
      </Panel>
      <Panel title="Delete your account" subtitle="Removes your sign-in for good. The mailboxes you connected are disconnected, and a workspace where you are the only person is suspended, with its data kept. A workspace with other people needs another admin first.">
        <Button variant="danger" onClick={() => setDeleting(true)}>
          Delete my account
        </Button>
      </Panel>
      <ConfirmDialog
        open={deleting}
        danger
        title="Delete your account?"
        confirmLabel="Delete my account"
        busy={remove.isPending}
        onCancel={() => {
          setDeleting(false);
          setConfirmation("");
          remove.reset();
        }}
        onConfirm={() => confirmation && remove.mutate()}
      >
        <p className="mb-3">This cannot be undone. Enter your password to confirm.</p>
        <Field label="Your password">{(p) => <Input {...p} type="password" autoComplete="current-password" value={confirmation} onChange={(e) => setConfirmation(e.target.value)} />}</Field>
        <Problem error={remove.error} className="mt-3" />
      </ConfirmDialog>
    </>
  );
}
