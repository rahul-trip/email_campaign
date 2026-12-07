/** Staff browse the directory and add, change or remove what it holds. Every change is audited. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { client, ok, type Schemas } from "../api/client";
import { Button, Empty } from "../ui/core";
import { Field, Input, Select } from "../ui/form";
import { Tabs } from "../ui/nav";
import { ConfirmDialog } from "../ui/overlay";
import { Check2, Dialog, Gate, Pill, Problem, Section, Table, Td, Th, When } from "./kit";
import { useParam } from "./nav";

type Entry = Schemas["DirectoryEntryOut"];
type Company = Schemas["DirectoryCompanyOut"];
const SIZE = 25;

export function DirectoryBrowser() {
  const [tab, setTab] = useParam("tab", "people");
  return (
    <Section title="Browse and edit" subtitle="Everything the directory holds. A change here is served to every customer at once.">
      <Tabs
        label="Directory"
        tabs={[
          { value: "people", label: "People and addresses" },
          { value: "companies", label: "Companies and patterns" },
        ]}
        value={tab === "companies" ? "companies" : "people"}
        onChange={setTab}
      />
      <div role="tabpanel" className="mt-4">{tab === "companies" ? <Companies /> : <People />}</div>
    </Section>
  );
}

function Pager({ page, total, onPage }: { page: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / SIZE));
  return (
    <div className="mt-3 flex items-center justify-between text-small text-muted">
      <span className="tnum">{total} in all · page {page + 1} of {pages}</span>
      <span className="flex gap-1">
        <Button variant="secondary" size="sm" disabled={page === 0} onClick={() => onPage(page - 1)}>Previous</Button>
        <Button variant="secondary" size="sm" disabled={page + 1 >= pages} onClick={() => onPage(page + 1)}>Next</Button>
      </span>
    </div>
  );
}

const removeButton = (onClick: () => void) => (
  <Button variant="tertiary" size="sm" onClick={onClick}>
    <span className="text-error">Remove</span>
  </Button>
);

function People() {
  const queryClient = useQueryClient();
  const [q, setQ] = useParam("q");
  const [page, setPage] = useState(0);
  const [editing, setEditing] = useState<Entry | "new" | null>(null);
  const [removing, setRemoving] = useState<Entry | null>(null);
  const [block, setBlock] = useState(false);
  const list = useQuery({ queryKey: ["admin", "directory", "entries", q, page], queryFn: () => ok(client.GET("/api/admin/directory/entries", { params: { query: { q, page } } })) });
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["admin", "directory"] });
  const remove = useMutation({
    mutationFn: async (e: Entry) => {
      const r = await client.DELETE("/api/admin/directory/entries/{entry_id}", { params: { path: { entry_id: e.id }, query: { block } } });
      if (!r.response.ok) throw new Error("That could not be removed.");
    },
    onSuccess: () => {
      setRemoving(null);
      setBlock(false);
      refresh();
    },
  });
  return (
    <>
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <Field label="Search" className="w-72">{(p) => <Input {...p} placeholder="Address, name or company" value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} />}</Field>
        <Button variant="primary" onClick={() => setEditing("new")}>Add a person</Button>
      </div>
      <Gate query={list} rows={4}>
        {(data) =>
          data.entries.length === 0 ? (
            <Empty title={q ? "Nothing matches" : "The directory is empty"} action={q ? <Button variant="secondary" onClick={() => setQ("")}>Clear the search</Button> : undefined} />
          ) : (
            <>
              <Table>
                <thead>
                  <tr>
                    <Th>Person</Th>
                    <Th>Address</Th>
                    <Th>Company</Th>
                    <Th>Status</Th>
                    <Th>Verified</Th>
                    <Th><span className="sr-only">Actions</span></Th>
                  </tr>
                </thead>
                <tbody>
                  {data.entries.map((e) => (
                    <tr key={e.id}>
                      <Td>
                        <span className="font-medium">{e.full_name}</span>
                        <span className="block text-label text-muted">{e.title ?? "No title"}</span>
                      </Td>
                      <Td className="font-mono text-small">{e.email}</Td>
                      <Td>{e.company_domain}</Td>
                      <Td>
                        <Pill tone={e.status === "verified" ? "good" : e.status === "invalid" ? "error" : "attention"}>{e.status === "verified" ? "Verified" : e.status === "invalid" ? "Invalid" : "Disputed"}</Pill>
                        {e.employment_status === "left" && <span className="ml-1 text-label text-muted">left the company</span>}
                      </Td>
                      <Td className="text-small whitespace-nowrap text-muted"><When iso={e.verified_at} /> · {e.source}</Td>
                      <Td className="text-right whitespace-nowrap">
                        <Button variant="tertiary" size="sm" onClick={() => setEditing(e)}>Edit</Button>
                        {removeButton(() => setRemoving(e))}
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
              <Pager page={page} total={data.total} onPage={setPage} />
            </>
          )
        }
      </Gate>
      {editing && <EditEntry entry={editing === "new" ? null : editing} onClose={() => setEditing(null)} onDone={() => { setEditing(null); refresh(); }} />}
      <ConfirmDialog open={Boolean(removing)} title={`Remove ${removing?.email ?? ""}?`} confirmLabel="Remove" danger busy={remove.isPending} onCancel={() => { setRemoving(null); setBlock(false); }} onConfirm={() => removing && remove.mutate(removing)}>
        It stops being served to every customer, with anything noted about it.
        <div className="mt-3">
          <Check2 label="Also never add this address again" hint="Use it when the person asked to be removed." checked={block} onChange={setBlock} />
        </div>
        <Problem error={remove.error} className="mt-2" />
      </ConfirmDialog>
    </>
  );
}

function EditEntry({ entry, onClose, onDone }: { entry: Entry | null; onClose: () => void; onDone: () => void }) {
  const [email, setEmail] = useState(entry?.email ?? "");
  const [first, setFirst] = useState(entry?.first_name ?? "");
  const [last, setLast] = useState(entry?.last_name ?? "");
  const [domain, setDomain] = useState(entry?.company_domain ?? "");
  const [title, setTitle] = useState(entry?.title ?? "");
  const [linkedin, setLinkedin] = useState(entry?.linkedin_url ?? "");
  const [status, setStatus] = useState(entry?.status ?? "verified");
  const [employment, setEmployment] = useState(entry?.employment_status ?? "unknown");
  const save = useMutation({
    mutationFn: () =>
      entry
        ? ok(client.PATCH("/api/admin/directory/entries/{entry_id}", { params: { path: { entry_id: entry.id } }, body: { email, first_name: first, last_name: last, title, linkedin_url: linkedin, status: status as "verified", employment_status: employment as "current" } }))
        : ok(client.POST("/api/admin/directory/entries", { body: { email, first_name: first, last_name: last, company_domain: domain, title: title || null, linkedin_url: linkedin || null } })),
    onSuccess: onDone,
  });
  return (
    <Dialog
      title={entry ? `Edit ${entry.full_name}` : "Add a person"}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="primary" busy={save.isPending} disabled={!email.includes("@") || !first.trim() || !last.trim() || (!entry && !domain.includes("."))} onClick={() => save.mutate()}>Save</Button>
        </>
      }
    >
      <div className="grid grid-cols-2 gap-3">
        <Field label="First name">{(p) => <Input {...p} value={first} onChange={(e) => setFirst(e.target.value)} />}</Field>
        <Field label="Last name">{(p) => <Input {...p} value={last} onChange={(e) => setLast(e.target.value)} />}</Field>
      </div>
      <Field label="Work email">{(p) => <Input {...p} type="email" value={email} onChange={(e) => setEmail(e.target.value)} />}</Field>
      {!entry && <Field label="Company website" hint="For example company.example.">{(p) => <Input {...p} value={domain} onChange={(e) => setDomain(e.target.value)} />}</Field>}
      <Field label="Job title">{(p) => <Input {...p} value={title} onChange={(e) => setTitle(e.target.value)} />}</Field>
      <Field label="LinkedIn profile">{(p) => <Input {...p} value={linkedin} onChange={(e) => setLinkedin(e.target.value)} />}</Field>
      {entry && (
        <div className="grid grid-cols-2 gap-3">
          <Field label="Address status" hint="Only verified is served.">
            {(p) => (
              <Select {...p} value={status} onChange={(e) => setStatus(e.target.value as typeof status)}>
                <option value="verified">Verified</option>
                <option value="disputed">Disputed</option>
                <option value="invalid">Invalid</option>
              </Select>
            )}
          </Field>
          <Field label="Still at the company?">
            {(p) => (
              <Select {...p} value={employment} onChange={(e) => setEmployment(e.target.value as typeof employment)}>
                <option value="unknown">Unknown</option>
                <option value="current">Yes</option>
                <option value="left">Left</option>
              </Select>
            )}
          </Field>
        </div>
      )}
      <Problem error={save.error} />
    </Dialog>
  );
}

function Companies() {
  const queryClient = useQueryClient();
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  const [editing, setEditing] = useState<Company | "new" | null>(null);
  const [removing, setRemoving] = useState<Company | null>(null);
  const list = useQuery({ queryKey: ["admin", "directory", "companies", q, page], queryFn: () => ok(client.GET("/api/admin/directory/companies", { params: { query: { q, page } } })) });
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["admin", "directory"] });
  const remove = useMutation({
    mutationFn: async (c: Company) => {
      const r = await client.DELETE("/api/admin/directory/companies/{domain}", { params: { path: { domain: c.domain } } });
      if (!r.response.ok) throw new Error("That could not be removed.");
    },
    onSuccess: () => {
      setRemoving(null);
      refresh();
    },
  });
  return (
    <>
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <Field label="Search" className="w-72">{(p) => <Input {...p} placeholder="By domain" value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} />}</Field>
        <Button variant="primary" onClick={() => setEditing("new")}>Add a company</Button>
      </div>
      <Gate query={list} rows={3}>
        {(data) =>
          data.companies.length === 0 ? (
            <Empty title={q ? "Nothing matches" : "No company patterns yet"} action={q ? <Button variant="secondary" onClick={() => setQ("")}>Clear the search</Button> : undefined} />
          ) : (
            <>
              <Table>
                <thead>
                  <tr>
                    <Th>Company</Th>
                    <Th>Country</Th>
                    <Th>Email pattern</Th>
                    <Th className="text-right">Agreeing</Th>
                    <Th><span className="sr-only">Actions</span></Th>
                  </tr>
                </thead>
                <tbody>
                  {data.companies.map((c) => (
                    <tr key={c.id}>
                      <Td>
                        <span className="font-medium">{c.domain}</span>
                        {c.name && <span className="block text-label text-muted">{c.name}</span>}
                      </Td>
                      <Td>{c.country_code ?? "Not known"}</Td>
                      <Td className="font-mono text-small">{c.email_pattern ?? "Not known"}</Td>
                      <Td className="tnum text-right">{c.pattern_confidence}</Td>
                      <Td className="text-right whitespace-nowrap">
                        <Button variant="tertiary" size="sm" onClick={() => setEditing(c)}>Edit</Button>
                        {removeButton(() => setRemoving(c))}
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
              <Pager page={page} total={data.total} onPage={setPage} />
            </>
          )
        }
      </Gate>
      {editing && <EditCompany company={editing === "new" ? null : editing} onClose={() => setEditing(null)} onDone={() => { setEditing(null); refresh(); }} />}
      <ConfirmDialog open={Boolean(removing)} title={`Remove ${removing?.domain ?? ""}?`} confirmLabel="Remove" danger busy={remove.isPending} onCancel={() => setRemoving(null)} onConfirm={() => removing && remove.mutate(removing)}>
        Its stored pattern stops being used. People and addresses at it are not removed.
        <Problem error={remove.error} className="mt-2" />
      </ConfirmDialog>
    </>
  );
}

function EditCompany({ company, onClose, onDone }: { company: Company | null; onClose: () => void; onDone: () => void }) {
  const [domain, setDomain] = useState(company?.domain ?? "");
  const [name, setName] = useState(company?.name ?? "");
  const [country, setCountry] = useState(company?.country_code ?? "");
  const [pattern, setPattern] = useState(company?.email_pattern ?? "");
  const save = useMutation({
    mutationFn: () => ok(client.PUT("/api/admin/directory/companies/{domain}", { params: { path: { domain: domain.trim() } }, body: { name: name || null, country_code: country || null, email_pattern: pattern || null } })),
    onSuccess: onDone,
  });
  return (
    <Dialog
      title={company ? `Edit ${company.domain}` : "Add a company"}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="primary" busy={save.isPending} disabled={!domain.includes(".")} onClick={() => save.mutate()}>Save</Button>
        </>
      }
    >
      <Field label="Website">{(p) => <Input {...p} value={domain} disabled={Boolean(company)} onChange={(e) => setDomain(e.target.value)} />}</Field>
      <Field label="Name">{(p) => <Input {...p} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Country code" hint="Two letters, for example GB.">{(p) => <Input {...p} value={country} maxLength={2} onChange={(e) => setCountry(e.target.value)} className="w-24" />}</Field>
        <Field label="Email pattern" hint="For example {first}.{last}. A pattern set here is trusted.">{(p) => <Input {...p} value={pattern} onChange={(e) => setPattern(e.target.value)} />}</Field>
      </div>
      <Problem error={save.error} />
    </Dialog>
  );
}
