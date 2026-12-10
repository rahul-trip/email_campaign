import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { ago, credits, usd } from "../lib/format";
import { AccessPill } from "./Customer";
import { Button, Empty, PageHeader } from "../ui/core";
import { ChipToggle, Field, Input, Select } from "../ui/form";
import { Dialog, Gate, KindBadge, KindOptions, Pill, Problem, SearchField, SortTh, Table, Td, Th, healthOf, useSort, type Kind } from "./kit";
import { A, useParam } from "./nav";
import { poll } from "../lib/poll";

type Row = Schemas["CustomerRowOut"];

export function CustomersPage() {
  const [q, setQ] = useParam("q");
  const sorter = useSort<Row>({ name: (r) => r.name.toLowerCase(), kind: (r) => r.kind, plan: (r) => r.plan_name, used: (r) => r.credits.used_milli, month: (r) => r.credits_milli, active: (r) => (r.last_active ? new Date(r.last_active).getTime() : 0), health: (r) => healthOf(r).word });
  const [plan, setPlan] = useParam("plan");
  const [access, setAccess] = useParam("access");
  const [kind, setKind] = useParam("kind");
  const [near, setNear] = useParam("near");
  const [waiting, setWaiting] = useParam("waiting");
  const [mailbox, setMailbox] = useParam("mailbox");
  const [inviting, setInviting] = useState(false);
  const query = {
    q: q || undefined,
    plan: plan || undefined,
    access: (access || undefined) as "full" | undefined,
    kind: (kind || undefined) as Kind | undefined,
    near_limit: near ? true : undefined,
    waiting: waiting ? true : undefined,
    mailbox_problem: mailbox ? true : undefined,
  };
  const rows = useQuery({ queryKey: ["admin", "customers", query], queryFn: () => ok(client.GET("/api/admin/customers", { params: { query } })), ...poll.lists });
  const plans = useQuery({ queryKey: ["admin", "plans"], queryFn: () => ok(client.GET("/api/admin/plans")) });
  const filtered = Boolean(q || plan || access || kind || near || waiting || mailbox);
  const clear = () => [setQ, setPlan, setAccess, setKind, setNear, setWaiting, setMailbox].forEach((set) => set(""));
  return (
    <>
      <PageHeader
        title="Customers"
        subtitle="Every customer on the platform. Open one to change its plan, credits or access."
        actions={
          <Button variant="primary" onClick={() => setInviting(true)}>
            <Plus className="size-4" aria-hidden /> Invite customer
          </Button>
        }
      />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <SearchField label="Search" className="w-64" placeholder="Name or address" />
        <Field label="Plan">
          {(p) => (
            <Select {...p} value={plan} onChange={(e) => setPlan(e.target.value)}>
              <option value="">All</option>
              {plans.data?.plans.map((pl) => (
                <option key={pl.code} value={pl.code}>
                  {pl.name}
                </option>
              ))}
              <option value="unlimited">Unlimited</option>
            </Select>
          )}
        </Field>
        <Field label="Access">
          {(p) => (
            <Select {...p} value={access} onChange={(e) => setAccess(e.target.value)}>
              <option value="">All</option>
              <option value="full">Open</option>
              <option value="read_only">Ended (read-only)</option>
              <option value="locked">Closed</option>
            </Select>
          )}
        </Field>
        <Field label="Kind">
          {(p) => (
            <Select {...p} value={kind} onChange={(e) => setKind(e.target.value)}>
              <option value="">All</option>
              <KindOptions />
            </Select>
          )}
        </Field>
        <div className="flex flex-wrap items-center gap-2 pb-1.5" role="group" aria-label="Show only">
          <ChipToggle picked={Boolean(near)} onToggle={() => setNear(near ? "" : "1")}>Near a limit</ChipToggle>
          <ChipToggle picked={Boolean(waiting)} onToggle={() => setWaiting(waiting ? "" : "1")}>Waiting for credits</ChipToggle>
          <ChipToggle picked={Boolean(mailbox)} onToggle={() => setMailbox(mailbox ? "" : "1")}>Mailbox problem</ChipToggle>
        </div>
      </div>
      <Gate query={rows} rows={6}>
        {(all) =>
          all.length === 0 ? (
            <Empty title="No customer matches" action={filtered ? <Button variant="secondary" onClick={clear}>Clear the filters</Button> : <Button variant="primary" onClick={() => setInviting(true)}>Invite the first one</Button>}>
              {filtered ? "Change or clear the filters." : "No customer has been invited yet."}
            </Empty>
          ) : (
            <Table>
              <thead>
                <tr>
                  <SortTh id="name" label="Customer" s={sorter} />
                  <SortTh id="kind" label="Kind" s={sorter} />
                  <SortTh id="plan" label="Plan" s={sorter} />
                  <Th>Access</Th>
                  <SortTh id="used" label="AI credits used" s={sorter} className="text-right" />
                  <SortTh id="month" label="Used this month" s={sorter} className="text-right" />
                  <Th>Skips directory</Th>
                  <SortTh id="active" label="Last activity" s={sorter} />
                  <SortTh id="health" label="Health" s={sorter} />
                </tr>
              </thead>
              <tbody>
                {sorter.apply(all).map((row) => (
                  <CustomerLine key={row.id} row={row} />
                ))}
              </tbody>
            </Table>
          )
        }
      </Gate>
      {inviting && <InviteDialog onClose={() => setInviting(false)} />}
    </>
  );
}

function CustomerLine({ row }: { row: Row }) {
  const health = healthOf(row);
  return (
    <tr className="hover:bg-surface-2">
      <Td label="Customer">
        <A to="/customers/$id" params={{ id: row.id }} className="font-semibold text-ink hover:text-primary hover:underline">
          {row.name}
        </A>
        <span className="block font-mono text-label text-muted">{row.slug}</span>
      </Td>
      <Td label="Kind">
        <KindBadge kind={row.kind} />
      </Td>
      <Td label="Plan">{row.plan_name}</Td>
      <Td label="Customer">
        <AccessPill row={row} />
      </Td>
      <Td label="AI credits used" className="tnum text-right">
        {credits(row.credits.used_milli, false)} / {row.credits.allowance == null ? "No limit" : row.credits.allowance}
        {row.credits.allowance ? <span className="mt-1 block h-1.5 overflow-hidden rounded-full bg-surface-3"><span className={row.credits.used_milli >= row.credits.allowance * 1000 ? "block h-full bg-error" : row.credits.used_milli >= row.credits.allowance * 800 ? "block h-full bg-attention" : "block h-full bg-primary"} style={{ width: `${Math.min(100, row.credits.used_milli / row.credits.allowance / 10)}%` }} /></span> : null}
        {row.waiting > 0 && <span className="ml-2 inline-block"><Pill tone="attention">{row.waiting} waiting</Pill></span>}
      </Td>
      <Td label="Used this month" className="tnum text-right">
        {credits(row.credits_milli, false)}
        <span className="block text-label text-muted">{usd(row.cost_micro_usd)} cost</span>
      </Td>
      <Td label="Skips directory" className="text-muted">{row.features.includes("directory_bypass") ? "Allowed" : "Off"}</Td>
      <Td label="Last activity" className="text-muted">{row.last_active ? ago(row.last_active) : "Never"}</Td>
      <Td label="Health">
        <Pill tone={health.tone}>{health.word}</Pill>
      </Td>
    </tr>
  );
}

function InviteDialog({ onClose }: { onClose: () => void }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [website, setWebsite] = useState("");
  const [email, setEmail] = useState("");
  const [kind, setKind] = useState<Kind>("seller");
  const seeker = kind === "job_seeker";
  const invite = useMutation({
    mutationFn: () => ok(client.POST("/api/admin/customers", { body: { name: name.trim(), website: seeker ? "" : website.trim(), admin_email: email.trim(), kind } })),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["admin"] }),
  });
  return (
    <Dialog
      title="Invite a customer"
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {invite.isSuccess ? "Close" : "Cancel"}
          </Button>
          {!invite.isSuccess && (
            <Button variant="primary" busy={invite.isPending} disabled={!name.trim() || !email.includes("@")} onClick={() => invite.mutate()}>
              Create and invite
            </Button>
          )}
        </>
      }
    >
      {invite.isSuccess ? (
        <p role="status" className="text-body">
          Created. {invite.data.invited} has an invitation by email; they set a password and start the guided setup. The new workspace is on the default plan.
        </p>
      ) : (
        <>
          <Field label="Kind" hint="What they will use Outbound for. It cannot be changed later.">
            {(p) => (
              <Select {...p} value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
                <KindOptions />
              </Select>
            )}
          </Field>
          <Field label={seeker ? "Their name" : "Company name"}>{(p) => <Input {...p} value={name} onChange={(e) => setName(e.target.value)} autoFocus />}</Field>
          {!seeker && <Field label="Website" hint="Optional. Fills in their profile.">{(p) => <Input {...p} value={website} onChange={(e) => setWebsite(e.target.value)} placeholder="company.example" />}</Field>}
          <Field label={seeker ? "Their email" : "First admin's email"}>{(p) => <Input {...p} type="email" value={email} onChange={(e) => setEmail(e.target.value)} />}</Field>
          <Problem error={invite.error} />
        </>
      )}
    </Dialog>
  );
}
