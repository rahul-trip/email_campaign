import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { client, ok } from "../api/client";
import { credits } from "../lib/format";
import { Button, Empty, PageHeader } from "../ui/core";
import { Field, Input } from "../ui/form";
import { DirectoryBrowser } from "./DirectoryBrowser";
import { DirectorySync } from "./DirectorySync";
import { Gate, Problem, Section, Stat, Table, Td, Th, When } from "./kit";

export function DirectoryPage() {
  const queryClient = useQueryClient();
  const overview = useQuery({ queryKey: ["admin", "directory"], queryFn: () => ok(client.GET("/api/admin/directory")) });
  const resolve = useMutation({
    mutationFn: (v: { id: string; accept: boolean }) => ok(client.POST("/api/admin/directory/flags/{flag_id}/resolve", { params: { path: { flag_id: v.id } }, body: { accept: v.accept, note: "" } })),
    onSuccess: (data) => queryClient.setQueryData(["admin", "directory"], data),
  });
  const [key, setKey] = useState("");
  const history = useQuery({
    queryKey: ["admin", "directory", "history", key],
    queryFn: () => ok(client.GET("/api/admin/directory/history", { params: { query: { key } } })),
    enabled: key.trim().length >= 3,
  });
  return (
    <>
      <PageHeader title="Directory" subtitle="Verified facts shared between customers. Nothing here shows who contributed or looked something up." />
      <Gate query={overview} rows={4}>
        {(data) => {
          const f = data.figures;
          return (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
                <Stat label="Companies" value={f.companies} />
                <Stat label="People" value={f.people} />
                <Stat label="Addresses" value={f.emails} />
                <Stat label="Hits this month" value={`${f.hits} of ${f.lookups}`} />
                <Stat label="AI credits saved" value={credits(f.saved_credits_milli)} hint="this month" />
              </div>
              <Section title={`Reports to decide (${data.flags.length})`} subtitle="Until you decide, the reported address is not served to anyone.">
                <Problem error={resolve.error} className="mb-2" />
                {data.flags.length === 0 ? (
                  <Empty title="Nothing waiting">Reports from customers and from the public remove-my-data page show here.</Empty>
                ) : (
                  <Table>
                    <thead>
                      <tr>
                        <Th>Fact</Th>
                        <Th>What is wrong</Th>
                        <Th>Reported</Th>
                        <Th><span className="sr-only">Decision</span></Th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.flags.map((flag) => (
                        <tr key={flag.id}>
                          <Td label="Fact" className="font-mono text-small">{flag.target_key}</Td>
                          <Td label="What is wrong">{flag.field.replaceAll("_", " ")}</Td>
                          <Td label="Reported" className="text-muted"><When iso={flag.created_at} time /></Td>
                          <Td className="text-right whitespace-nowrap max-sm:justify-end">
                            <Button variant="secondary" size="sm" busy={resolve.isPending && resolve.variables?.id === flag.id && resolve.variables.accept} onClick={() => resolve.mutate({ id: flag.id, accept: true })}>Accept correction</Button>
                            <Button variant="tertiary" size="sm" busy={resolve.isPending && resolve.variables?.id === flag.id && !resolve.variables.accept} onClick={() => resolve.mutate({ id: flag.id, accept: false })}>Reject</Button>
                          </Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                )}
              </Section>
              <Section title="Look up one fact" subtitle="An address or a domain: when each source last confirmed it.">
                <Field label="Address or domain" className="max-w-md">{(p) => <Input {...p} type="search" value={key} placeholder="name@company.example or company.example" onChange={(e) => setKey(e.target.value)} onKeyDown={(e) => e.key === "Escape" && setKey("")} />}</Field>
                {key.trim().length > 0 && key.trim().length < 3 && <p className="mt-2 text-small text-muted">Type at least 3 characters.</p>}
                {history.data && (
                  <ul className="mt-3 space-y-1 text-small">
                    {history.data.length === 0 && <li className="text-muted">Nothing observed.</li>}
                    {history.data.map((row, i) => (
                      <li key={i}>
                        <When iso={row.at} time /> · {row.target} · from {row.source}
                      </li>
                    ))}
                  </ul>
                )}
              </Section>
              <DirectorySync />
              <DirectoryBrowser counts={{ people: f.emails, companies: f.companies }} />
              {f.unfolded > 0 && <p className="text-small text-muted">{f.unfolded} new observations are waiting for the next pass.</p>}
            </div>
          );
        }}
      </Gate>
    </>
  );
}
