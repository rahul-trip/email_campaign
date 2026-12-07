import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { CheckCircle2, ChevronRight, PenLine, SkipForward } from "lucide-react";
import { client, ok, type Schemas } from "../../api/client";
import { shortDay } from "../../lib/format";
import { Block, Card, ErrorState } from "../../ui/core";

type Contact = Schemas["ContactOut"];

const STATE = {
  drafted: { icon: PenLine, word: "Drafted", tone: "bg-surface-3 text-ink-2" },
  sent: { icon: CheckCircle2, word: "Sent", tone: "bg-good-soft text-good" },
  skipped: { icon: SkipForward, word: "Skipped", tone: "bg-stopped-soft text-stopped" },
} as const;

/** The LinkedIn messages written for people here: who, when, and whether it was sent. Left out when there are none. */
export function LinkedInCard({ companyId, contacts, archived }: { companyId: string; contacts: Contact[]; archived?: boolean }) {
  const drafts = useQuery({
    queryKey: ["linkedin-lead", companyId],
    queryFn: () => ok(client.GET("/api/companies/{company_id}/linkedin", { params: { path: { company_id: companyId } } })),
  });
  if (drafts.isPending) return <Block className="h-32" />;
  if (drafts.isError)
    return (
      <Card className="p-5">
        <ErrorState title="We couldn't load the LinkedIn messages" onRetry={() => void drafts.refetch()} />
      </Card>
    );
  if (!drafts.data.length) return null;
  const name = (id: string) => contacts.find((c) => c.id === id)?.full_name ?? "Someone here";
  return (
    <Card as="section" aria-labelledby="linkedin" className="p-5">
      <h2 id="linkedin" className="mb-2 text-title font-semibold text-ink">
        LinkedIn messages
      </h2>
      <ul className="divide-y divide-line">
        {drafts.data.map((d) => {
          const s = STATE[d.state as keyof typeof STATE] ?? STATE.drafted;
          const at = d.state === "sent" ? (d.sent_at ?? d.created_at) : d.state === "drafted" ? d.created_at : null;
          return (
            <li key={d.id}>
              {archived ? (
                // The LinkedIn page leaves archived records out, so there is nowhere to open.
                <div className="flex min-h-12 items-center justify-between gap-3 py-2 text-body text-ink">
                <span className="min-w-0 truncate">
                  {name(d.contact_id)}
                  {at && <span className="tnum text-ink-2"> · {shortDay(at)}</span>}
                </span>
                <span className="flex items-center gap-2">
                  <span className={`inline-flex min-h-6 items-center gap-1 rounded-full px-2.5 text-label font-semibold ${s.tone}`}>
                    <s.icon className="size-3.5" aria-hidden /> {s.word}
                  </span>
                  </span>
                </div>
              ) : (
              <Link
                to="/linkedin"
                search={{ company: companyId } as never}
                className="group flex min-h-12 items-center justify-between gap-3 py-2 text-body text-ink hover:text-primary"
              >
                <span className="min-w-0 truncate">
                  {name(d.contact_id)}
                  {at && <span className="tnum text-ink-2"> · {shortDay(at)}</span>}
                </span>
                <span className="flex items-center gap-2">
                  <span className={`inline-flex min-h-6 items-center gap-1 rounded-full px-2.5 text-label font-semibold ${s.tone}`}>
                    <s.icon className="size-3.5" aria-hidden /> {s.word}
                  </span>
                  <ChevronRight className="size-4 text-faint group-hover:text-primary" aria-hidden />
                </span>
              </Link>
              )}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
