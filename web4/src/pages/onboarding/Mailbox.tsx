/**
 * Connecting a work mailbox, the same calls Settings uses: Microsoft or Google through a sign-in
 * (offered only when the server has it) or any IMAP account with an app password. Used by the
 * customer flow's last step and by the job flow's "Approve and save to drafts".
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Mail, Plus, RefreshCw } from "lucide-react";
import { useState } from "react";
import { ApiProblem, client, ok, type Schemas } from "../../api/client";
import { ago } from "../../lib/format";
import { Block, Button } from "../../ui/core";
import { Field, Input, Select } from "../../ui/form";
import { StatusBadge } from "../../ui/badges";
import { Notice } from "../../ui/Notice";
import { Dialog, SaveError } from "./Frame";

export type Box = Schemas["MailboxOut"];

export const useMailboxes = () => useQuery({ queryKey: ["mailboxes"], queryFn: () => ok(client.GET("/api/mailboxes")) });

/** The mailbox drafts will be saved in: the default working one, else any working one. */
export const senderOf = (boxes: Box[] | undefined): Box | undefined => boxes?.find((b) => b.is_default && b.status === "active") ?? boxes?.find((b) => b.status === "active");

const GATEWAY: Record<string, string> = { imap: "IMAP", gmail: "Google", graph: "Microsoft 365", emailengine: "EmailEngine", smartlead: "Smartlead", instantly: "Instantly" };
const STATE: Record<Box["status"], { kind: "verified" | "check" | "fail" | "unknown"; label: string }> = {
  active: { kind: "verified", label: "Working" },
  paused: { kind: "unknown", label: "Paused" },
  error: { kind: "fail", label: "Problem" },
  needs_reconnect: { kind: "check", label: "Connect again" },
};
const message = (e: unknown) => (e instanceof ApiProblem ? e.message : e instanceof Error ? e.message : null);

export function MailboxConnect({ onConnected }: { onConnected?: () => void }) {
  const queryClient = useQueryClient();
  const boxes = useMailboxes();
  const options = useQuery({ queryKey: ["mailbox-options"], queryFn: () => ok(client.GET("/api/mailboxes/options")) });
  const [imap, setImap] = useState(false);
  const gateways = options.data?.gateways ?? ["imap"];
  const oauth = useMutation({
    mutationFn: (gateway: "gmail" | "graph") => ok(client.POST("/api/mailboxes/oauth/start", { body: { gateway } })),
    // Leaves for the provider's sign-in page and comes back to the app.
    onSuccess: ({ url }) => window.location.assign(url),
  });
  const test = useMutation({
    mutationFn: (id: string) => ok(client.POST("/api/mailboxes/{mailbox_id}/test", { params: { path: { mailbox_id: id } } })),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["mailboxes"] }),
  });
  const done = () => {
    setImap(false);
    void queryClient.invalidateQueries({ queryKey: ["mailboxes"] });
    void queryClient.invalidateQueries({ queryKey: ["setup"] });
    onConnected?.();
  };
  return (
    <div className="space-y-4">
      {boxes.isPending && <Block className="h-16" />}
      {boxes.isError && <Notice tone="error" title="We could not read your mailboxes" action={<Button size="sm" onClick={() => void boxes.refetch()}>Try again</Button>}>Nothing was lost.</Notice>}
      {boxes.data?.map((b) => {
        const s = STATE[b.status];
        return (
          <div key={b.id} className="card flex flex-wrap items-center gap-3 p-4">
            <Mail className="size-5 text-muted" aria-hidden />
            <div className="min-w-0 flex-1">
              <div className="truncate text-body font-semibold">{b.address}</div>
              <div className="text-small text-muted">
                {GATEWAY[b.gateway] ?? b.gateway}
                {b.last_checked_at ? ` · checked ${ago(b.last_checked_at)}` : ""}
              </div>
            </div>
            <StatusBadge kind={s.kind} label={s.label} />
            <Button size="sm" busy={test.isPending && test.variables === b.id} onClick={() => test.mutate(b.id)}>
              <RefreshCw className="size-3.5" aria-hidden /> Test
            </Button>
          </div>
        );
      })}
      {test.data && <p role="status" className={test.data.ok ? "text-small text-good" : "text-small text-error"}>{test.data.detail}</p>}
      <SaveError message={message(test.error)} />
      <div>
        <div className="mb-2 text-small font-semibold text-ink-2">{boxes.data?.length ? "Connect another" : "Your mailbox"}</div>
        <div className="flex flex-wrap gap-2">
          {gateways.includes("graph") && (
            <Button busy={oauth.isPending && oauth.variables === "graph"} onClick={() => oauth.mutate("graph")}>
              <Plus className="size-4" aria-hidden /> Microsoft 365 / Outlook
            </Button>
          )}
          {gateways.includes("gmail") && (
            <Button busy={oauth.isPending && oauth.variables === "gmail"} onClick={() => oauth.mutate("gmail")}>
              <Plus className="size-4" aria-hidden /> Google Workspace / Gmail
            </Button>
          )}
          <Button onClick={() => setImap(true)}>
            <Plus className="size-4" aria-hidden /> Other mail (IMAP)
          </Button>
        </div>
        {!gateways.includes("graph") && !gateways.includes("gmail") && <p className="mt-2 text-small text-muted">Signing in with Microsoft or Google is not set up on this server yet, so only IMAP is offered.</p>}
        <SaveError message={message(oauth.error)} />
      </div>
      <p className="text-small text-muted">Outbound saves approved messages as drafts in this mailbox. You read them and press Send yourself; nothing is sent for you. Passwords and sign-in tokens are stored encrypted.</p>
      <ImapDialog open={imap} onClose={() => setImap(false)} onDone={done} />
    </div>
  );
}

function ImapDialog({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const [address, setAddress] = useState("");
  const [host, setHost] = useState("");
  const [port, setPort] = useState<993 | 143>(993);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const connect = useMutation({
    mutationFn: () => ok(client.POST("/api/mailboxes/imap", { body: { address: address.trim(), host: host.trim(), port, username: username.trim() || null, password } })),
    onSuccess: () => {
      setPassword("");
      onDone();
    },
  });
  const missing = !address.includes("@") ? "Enter the full email address." : !host.trim() ? "Enter the IMAP server, such as imap.example.com." : !password ? "Enter the app password." : null;
  return (
    <Dialog
      open={open}
      title="Connect an IMAP mailbox"
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" busy={connect.isPending} disabled={Boolean(missing)} disabledReason="Fill in what is missing first." onClick={() => connect.mutate()}>
            Test and connect
          </Button>
        </>
      }
    >
      <p className="text-small text-muted">Use an app password if your provider offers one. We sign in once to check the login and find the Drafts and Sent folders before saving anything.</p>
      <Field label="Email address">{(p) => <Input {...p} type="email" value={address} onChange={(e) => setAddress(e.target.value)} autoFocus />}</Field>
      <div className="grid grid-cols-3 gap-3">
        <Field label="IMAP server" className="col-span-2">
          {(p) => <Input {...p} value={host} onChange={(e) => setHost(e.target.value)} placeholder="imap.example.com" />}
        </Field>
        <Field label="Port" hint={port === 993 ? "Encrypted" : "Upgraded to encrypted"}>
          {(p) => (
            <Select {...p} value={port} onChange={(e) => setPort(Number(e.target.value) as 993 | 143)}>
              <option value={993}>993</option>
              <option value={143}>143</option>
            </Select>
          )}
        </Field>
      </div>
      <Field label="User name" hint="Leave empty if it is the email address.">
        {(p) => <Input {...p} value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="off" />}
      </Field>
      <Field label="App password" hint={missing && address ? missing : undefined}>
        {(p) => <Input {...p} type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" />}
      </Field>
      <SaveError message={message(connect.error)} />
    </Dialog>
  );
}
