import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { Button, PageHeader } from "../ui/core";
import { Field, Switch, Textarea } from "../ui/form";
import { Notice } from "../ui/Notice";
import { ConfirmDialog } from "../ui/overlay";
import { Gate, Problem, READ_ONLY, Saved, Section, useStaff } from "./kit";

type Settings = Schemas["PlatformSettingsOut"];

export function AdminSettingsPage() {
  const settings = useQuery({ queryKey: ["admin", "settings"], queryFn: () => ok(client.GET("/api/admin/settings")) });
  return (
    <>
      <PageHeader title="Settings" subtitle="Switches that affect every customer. The engine's own switch is on the Overview." />
      <Gate query={settings}>{(s) => <Form key={s.version} s={s} />}</Gate>
    </>
  );
}

function Form({ s }: { s: Settings }) {
  const queryClient = useQueryClient();
  const { isSuper } = useStaff();
  const [announcement, setAnnouncement] = useState(s.announcement);
  const [asking, setAsking] = useState<"country" | "superadmin" | null>(null);
  useEffect(() => setAnnouncement(s.announcement), [s.announcement]);
  const patch = useMutation({
    mutationFn: (changes: Partial<Omit<Settings, "version">>) => ok(client.PATCH("/api/admin/settings", { body: { version: s.version, ...changes } })),
    onSuccess: () => {
      setAsking(null);
      void queryClient.invalidateQueries({ queryKey: ["admin"] });
    },
  });
  return (
    <div className="space-y-4">
      {s.kill_runs && (
        <Notice tone="error" title="The engine is stopped for every customer">
          Start it again from the Overview.
        </Notice>
      )}
      <h2 className="text-heading font-semibold text-ink">Controls</h2>
      <Section title="Country rules" subtitle="Rules that hold or block records because of their country (consent, companies only, no cold email). They apply to every customer without a choice of their own; change one customer on its page.">
        <div className="flex items-center gap-3">
          <Switch label="Apply country rules" checked={s.country_rules_enabled} onChange={() => setAsking("country")} />
          <span className="text-body">{s.country_rules_enabled ? "On" : "Off"}</span>
        </div>
        <p className="mt-2 text-small text-muted">
          {s.country_rules_enabled
            ? "On: each customer's admins may still switch their own off."
            : "Off: nothing is held or blocked by its country, and the sender is responsible for following local law. The do-not-contact list, opt-outs and email footers still apply."}
        </p>
        <Problem error={asking ? null : patch.error} className="mt-3" />
      </Section>
      <Section title="Announcement" subtitle="Shown at the top of every workspace. Empty: none.">
        <Field label="Message">{(p) => <Textarea {...p} rows={2} value={announcement} onChange={(e) => setAnnouncement(e.target.value)} />}</Field>
        <div className="mt-3 flex items-center gap-3">
          <Button variant="primary" busy={patch.isPending && !asking} disabled={announcement === s.announcement} onClick={() => patch.mutate({ announcement })}>Save</Button>
          <Saved show={patch.isSuccess && announcement === s.announcement} />
        </div>
      </Section>
      <section aria-labelledby="danger-zone" className="rounded-card border border-error bg-surface p-5">
        <h2 id="danger-zone" className="text-heading font-semibold text-error">Danger zone (alpha only)</h2>
        <h3 className="mt-3 font-semibold">Superadmin viewing</h3>
        <p className="mb-3 text-small text-muted">Lets a superadmin open any workspace, read-only, for support. Every visit is audited. Switch it off once a proper support role exists.</p>
        <div className="flex items-center gap-3" title={isSuper ? undefined : READ_ONLY}>
          <Switch label="A superadmin may view any workspace" checked={s.superadmin_enabled} disabled={!isSuper} onChange={() => setAsking("superadmin")} />
          <span className="text-body">{s.superadmin_enabled ? "On" : "Off"}</span>
        </div>
        {!isSuper && <p className="mt-2 text-small text-muted">Only a superadmin can change this.</p>}
      </section>
      <ConfirmDialog open={asking === "country"} title={s.country_rules_enabled ? "Switch country rules off for everyone?" : "Switch country rules on for everyone?"} confirmLabel={s.country_rules_enabled ? "Switch off" : "Switch on"} danger={s.country_rules_enabled} busy={patch.isPending} onCancel={() => setAsking(null)} onConfirm={() => patch.mutate({ country_rules_enabled: !s.country_rules_enabled })}>
        It applies to every customer that has no choice of its own, from the next record.
        <Problem error={patch.error} className="mt-2" />
      </ConfirmDialog>
      <ConfirmDialog open={asking === "superadmin"} title={s.superadmin_enabled ? "Stop superadmins viewing workspaces?" : "Let superadmins view any workspace?"} confirmLabel={s.superadmin_enabled ? "Switch off" : "Switch on"} busy={patch.isPending} onCancel={() => setAsking(null)} onConfirm={() => patch.mutate({ superadmin_enabled: !s.superadmin_enabled })}>
        Every visit is recorded in the audit log.
        <Problem error={patch.error} className="mt-2" />
      </ConfirmDialog>
    </div>
  );
}
