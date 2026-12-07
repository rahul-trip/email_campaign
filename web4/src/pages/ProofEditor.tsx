import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useBlocker, useParams } from "@tanstack/react-router";
import {
  ArrowLeft,
  Briefcase,
  Eye as EyeIcon,
  Plus,
  RotateCcw,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { ApiProblem, client, ok } from "../api/client";
import { isViewing, useCurrent } from "../app/session";
import { useMode } from "../mode/ModeContext";
import { Block, Button, Empty, ErrorState } from "../ui/core";
import { Notice } from "../ui/Notice";
import { ConfirmDialog, useToast } from "../ui/overlay";
import {
  claimOf,
  fromContent,
  limit,
  partOf,
  readLocal,
  stillClaims,
  textAt,
  toBody,
  viewOf,
  withText,
  withoutClaim,
  writeLocal,
  type Choices,
  type Draft,
  type PartKey,
} from "./proof/model";
import {
  ClaimBlock,
  FactsEditor,
  FiguresEditor,
  LimitedText,
  LinksEditor,
  PartCard,
  RecordEditor,
  RolesEditor,
  TechEditor,
  WorkEditor,
} from "./proof/Parts";
import { PagePreview } from "./proof/Preview";

type PartDef = { key: PartKey; title: string; summary: (d: Draft) => string };

/** The parts of the page, in the order the public page shows them. */
const PARTS: PartDef[] = [
  { key: "noticed", title: "What I noticed", summary: (d) => d.noticed },
  {
    key: "looking_for",
    title: "What I'm looking for",
    summary: (d) => d.looking_for,
  },
  {
    key: "figures",
    title: "Numbers",
    summary: (d) => d.figures.map((f) => `${f.value} ${f.label}`).join(" · "),
  },
  {
    key: "done",
    title: "Projects",
    summary: (d) => `${d.done.length} on the page`,
  },
  {
    key: "shared_tech",
    title: "Tools we share",
    summary: (d) => d.shared_tech.join(", "),
  },
  {
    key: "record",
    title: "Track record",
    summary: (d) =>
      d.record ? `${d.record.items.length} ${d.record.unit}` : "",
  },
  {
    key: "open_roles",
    title: "Their open roles",
    summary: (d) => d.open_roles.map((r) => r.title).join(", "),
  },
  { key: "ask", title: "The ask", summary: (d) => d.ask },
  { key: "links", title: "Links", summary: (d) => `${d.links.length} links` },
  {
    key: "facts_hidden",
    title: "Facts about me",
    summary: () => "Choose which facts show",
  },
];

const day = (iso?: string | null) =>
  iso
    ? new Date(iso).toLocaleDateString(undefined, {
        day: "numeric",
        month: "short",
        year: "numeric",
      })
    : "";

/**
 * One company's public page, edited. Left: the parts of the page; right: the page as that company
 * will see it, updating as the person types. Only the parts that changed are sent. A page that was
 * taken down can still be edited, but it stays down and can never be put back up.
 */
export function ProofEditorPage() {
  const { mode, words } = useMode();
  const { workspace } = useCurrent();
  const { companyId = "" } = useParams({ strict: false }) as {
    companyId?: string;
  };
  const viewing = isViewing(workspace);
  const queryClient = useQueryClient();
  const toast = useToast();
  const path = { params: { path: { company_id: companyId } } };

  const company = useQuery({
    queryKey: ["lead", companyId],
    queryFn: () => ok(client.GET("/api/companies/{company_id}", path)),
    enabled: mode === "job",
  });
  const page = useQuery({
    queryKey: ["proof-page", companyId],
    queryFn: () =>
      ok(client.GET("/api/companies/{company_id}/proof-page", path)),
    enabled: mode === "job",
  });
  const choices = useQuery({
    queryKey: ["proof-choices", companyId],
    queryFn: () =>
      ok(client.GET("/api/companies/{company_id}/proof-page/choices", path)),
    enabled: mode === "job",
  });

  const saved = page.data;
  const base = useMemo(
    () => (saved ? fromContent(saved.content) : null),
    [saved],
  );
  const [draft, setDraft] = useState<Draft | null>(null);
  const [stored, setStored] = useState<Draft | null>(null);
  const [open, setOpen] = useState<PartKey | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [restoring, setRestoring] = useState(false);
  const [problem, setProblem] = useState<{
    field?: string;
    text: string;
    conflict?: boolean;
  } | null>(null);
  const [undo, setUndo] = useState<Draft | null>(null);

  // Start from the saved page; offer a copy kept on this device when it differs.
  useEffect(() => {
    if (!base || draft) return;
    const local = readLocal(companyId);
    if (
      local &&
      local.version === saved?.row_version &&
      JSON.stringify(local.draft) !== JSON.stringify(base)
    )
      setStored(local.draft);
    setDraft(base);
  }, [base, draft, companyId, saved?.row_version]);

  const dirty =
    !!draft && !!base && JSON.stringify(draft) !== JSON.stringify(base);
  useEffect(() => {
    if (!draft || !saved) return;
    writeLocal(companyId, dirty ? { draft, version: saved.row_version } : null);
  }, [draft, dirty, companyId, saved]);
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  const leave = useBlocker({ shouldBlockFn: () => dirty, withResolver: true });

  const save = useMutation({
    mutationFn: (restore: boolean) => {
      if (!draft || !base || !saved) throw new Error("not ready");
      const body = restore
        ? { row_version: saved.row_version, restore: true }
        : toBody(draft, base, saved.content, saved.row_version);
      return ok(
        client.PUT("/api/companies/{company_id}/proof-page", { ...path, body }),
      );
    },
    onSuccess: (_, restore) => {
      setProblem(null);
      writeLocal(companyId, null);
      setDraft(null);
      setUndo(null);
      setRestoring(false);
      for (const k of ["proof-page", "proof-choices", "lead", "review"])
        void queryClient.invalidateQueries({ queryKey: [k] });
      toast({
        message: restore ? "Back to the engine's version." : "Page saved.",
      });
    },
    onError: (e) => {
      if (e instanceof ApiProblem && e.status === 409)
        setProblem({
          text: "Nothing was saved. Load the newer page; what you changed here stays.",
          conflict: true,
        });
      else if (e instanceof ApiProblem)
        setProblem({ field: e.field, text: e.message });
      else
        setProblem({
          text: "We could not save just now. Your edits are still here; try again.",
        });
    },
  });

  if (mode !== "job")
    return (
      <main className="mx-auto max-w-xl p-6">
        <Empty title="Pages belong to Job Search">
          A proof page is something a person looking for work shares with one
          company. A {words.name} workspace does not have them.
        </Empty>
      </main>
    );

  const name =
    company.data?.company.name ??
    company.data?.company.domain ??
    "this company";
  const down = saved?.state === "withdrawn";
  const view = draft && saved ? viewOf(draft, saved.content) : null;
  const warnings = (saved?.warnings ?? []).filter(
    (w) => !draft || stillClaims(draft, w),
  );
  const fieldProblem = problem?.field ? partOf(problem.field) : null;
  const over =
    draft && saved
      ? PARTS.some(
          (p) =>
            (p.key === "noticed" ||
              p.key === "looking_for" ||
              p.key === "ask") &&
            draft[p.key].trim().length > limit(saved.limits, p.key),
        )
      : false;

  // A removal (a shorter list, or a part taken off) can be undone until the next change.
  const set = (patch: Partial<Draft>) => {
    if (draft) {
      const fewer = (Object.keys(patch) as (keyof Draft)[]).some((k) => {
        const was = draft[k];
        const now = patch[k];
        if (Array.isArray(was) && Array.isArray(now))
          return now.length < was.length;
        if (k === "record")
          return (
            (was !== null && now === null) ||
            Boolean(
              was &&
              now &&
              (now as NonNullable<Draft["record"]>).items.length <
                (was as NonNullable<Draft["record"]>).items.length,
            )
          );
        return false;
      });
      setUndo(fewer ? draft : null);
    }
    setDraft((d) => (d ? { ...d, ...patch } : d));
  };
  const limits = saved?.limits;

  return (
    <div className="flex min-h-screen flex-col bg-bg">
      <div aria-hidden className="h-[3px] bg-accent-mode" />
      <header className="flex flex-wrap items-center gap-3 border-b border-line bg-surface px-4 py-2.5 sm:px-6">
        <Link
          to="/leads/$companyId"
          params={{ companyId }}
          aria-label="Back to the company"
          className="inline-flex size-10 items-center justify-center rounded-control text-ink-2 hover:bg-surface-2"
        >
          <ArrowLeft className="size-5" aria-hidden />
        </Link>
        <div className="min-w-0">
          <div className="truncate text-heading font-semibold text-ink">
            {name}
          </div>
          <div className="text-small text-muted">
            Your page for this company
          </div>
        </div>
        <span className="inline-flex min-h-6 items-center gap-1.5 rounded-full border border-line bg-surface px-2.5 text-label font-semibold text-ink">
          <Briefcase className="size-3.5 text-accent-mode" aria-hidden />
          {words.name}
        </span>
        <div className="mx-auto">
          {dirty && (
            <span className="inline-flex min-h-6 items-center rounded-full bg-attention-soft px-2.5 text-label font-semibold text-attention">
              Unsaved changes
            </span>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {saved?.can_restore && !viewing && (
            <Button variant="tertiary" onClick={() => setRestoring(true)}>
              <RotateCcw className="size-4" aria-hidden /> Back to the engine's
              version
            </Button>
          )}
          <Button
            variant="secondary"
            onClick={() => setPreviewing(true)}
            disabled={!view}
          >
            <EyeIcon className="size-4" aria-hidden /> Preview
          </Button>
          <Button
            variant="primary"
            busy={save.isPending}
            disabled={!dirty || over || viewing}
            onClick={() => save.mutate(false)}
          >
            Save
          </Button>
        </div>
      </header>

      {down && (
        <Notice
          tone="warn"
          title="This page is taken down"
          className="mx-4 mt-4 sm:mx-6"
        >
          Its address no longer works, and it can't be put back up. Edits you
          save stay private.
        </Notice>
      )}
      {viewing && (
        <Notice
          tone="info"
          title="Read-only access"
          className="mx-4 mt-4 sm:mx-6"
        >
          You can read this page but not change it.
        </Notice>
      )}
      {stored && draft && (
        <Notice
          tone="info"
          title="You have edits kept on this device"
          className="mx-4 mt-4 sm:mx-6"
          action={
            <div className="flex gap-2">
              <Button
                size="sm"
                variant="secondary"
                onClick={() => {
                  setDraft(stored);
                  setStored(null);
                }}
              >
                Restore
              </Button>
              <Button
                size="sm"
                variant="tertiary"
                onClick={() => {
                  writeLocal(companyId, null);
                  setStored(null);
                }}
              >
                Discard
              </Button>
            </div>
          }
        >
          They were not saved to the page yet.
        </Notice>
      )}
      {problem && !problem.field && (
        <Notice
          tone="error"
          title={
            problem.conflict ? "This page changed in another tab" : "Not saved"
          }
          className="mx-4 mt-4 sm:mx-6"
          action={
            problem.conflict ? (
              <Button
                size="sm"
                variant="secondary"
                busy={page.isFetching}
                onClick={() =>
                  void page
                    .refetch()
                    .then(
                      () => (
                        setProblem(null),
                        toast({
                          message:
                            "Loaded. What you changed here is kept. Save to use it.",
                        })
                      ),
                    )
                }
              >
                Load the newer page
              </Button>
            ) : undefined
          }
        >
          {problem.text}
        </Notice>
      )}
      {undo && (
        <p
          role="status"
          className="mx-4 mt-4 flex items-center gap-2 text-small text-ink-2 sm:mx-6"
        >
          Removed.
          <Button
            size="sm"
            variant="tertiary"
            onClick={() => (setDraft(undo), setUndo(null))}
          >
            Undo
          </Button>
        </p>
      )}

      {page.isError ? (
        <div className="p-6">
          {page.error instanceof ApiProblem && page.error.status === 404 ? (
            <Empty title="This company has no page yet">
              It's written together with the {words.message.toLowerCase()}.
            </Empty>
          ) : (
            <ErrorState onRetry={() => void page.refetch()} />
          )}
        </div>
      ) : !draft || !saved || !view ? (
        <div className="grid flex-1 gap-4 p-4 lg:grid-cols-2 sm:p-6">
          <div className="space-y-3">
            {[0, 1, 2, 3].map((i) => (
              <Block key={i} className="h-24" />
            ))}
          </div>
          <Block className="h-[32rem]" />
        </div>
      ) : (
        <fieldset
          disabled={viewing}
          className="grid min-h-0 flex-1 gap-0 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]"
        >
          <div className="min-w-0 space-y-3 p-4 sm:p-6">
            <h2 className="text-label font-semibold tracking-wide text-muted uppercase">
              Parts of the page
            </h2>
            {PARTS.map((p) => {
              const claims = warnings.filter(
                (w) => partOf(w.field) === (p.key === "done" ? "done" : p.key),
              );
              const isOpen = open === p.key;
              const toggle = () => setOpen(isOpen ? null : p.key);
              const err = fieldProblem === p.key ? problem?.text : null;
              const text = (
                k: "noticed" | "looking_for" | "ask",
                label: string,
              ) => (
                <LimitedText
                  label={label}
                  value={draft[k]}
                  onChange={(v) => set({ [k]: v })}
                  max={limit(limits, k)}
                  rows={4}
                />
              );
              return (
                <PartCard
                  key={p.key}
                  title={p.title}
                  summary={p.summary(draft)}
                  open={isOpen}
                  onToggle={toggle}
                  aside={
                    view.edited.includes(p.key) ? (
                      <span
                        title="You changed this. The engine will not write over it."
                        className="inline-flex min-h-6 items-center rounded-full bg-accent-mode-soft px-2.5 text-label font-semibold text-ink"
                      >
                        Yours
                      </span>
                    ) : undefined
                  }
                  error={err}
                  below={claims.map((w) => (
                    <ClaimBlock
                      key={w.field}
                      warning={w}
                      onRemove={() => {
                        const t = textAt(draft, w.field);
                        const c = claimOf(w.text);
                        if (t !== null && c)
                          setDraft(
                            withText(draft, w.field, withoutClaim(t, c)),
                          );
                      }}
                    />
                  ))}
                >
                  {p.key === "noticed" &&
                    text("noticed", "What I noticed about them")}
                  {p.key === "looking_for" &&
                    text("looking_for", "What I'm looking for")}
                  {p.key === "ask" && text("ask", "The ask")}
                  {p.key === "done" && (
                    <WorkEditor
                      draft={draft}
                      set={(done) => set({ done })}
                      limits={limits}
                      choices={choices.data as Choices | undefined}
                      company={name}
                    />
                  )}
                  {p.key === "figures" && (
                    <FiguresEditor
                      items={draft.figures}
                      set={(figures) => set({ figures })}
                      limits={limits}
                    />
                  )}
                  {p.key === "shared_tech" && (
                    <TechEditor
                      items={draft.shared_tech}
                      set={(shared_tech) => set({ shared_tech })}
                      limits={limits}
                    />
                  )}
                  {p.key === "record" &&
                    (draft.record ? (
                      <RecordEditor
                        record={draft.record}
                        set={(record) => set({ record })}
                        limits={limits}
                        source={saved.content.record?.source ?? null}
                      />
                    ) : (
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() =>
                          set({
                            record: {
                              unit: "",
                              items: [{ value: "", label: "" }],
                              source: "",
                            },
                          })
                        }
                      >
                        <Plus className="size-4" aria-hidden /> Add a track
                        record
                      </Button>
                    ))}
                  {p.key === "open_roles" && (
                    <RolesEditor
                      items={draft.open_roles}
                      set={(open_roles) => set({ open_roles })}
                      limits={limits}
                    />
                  )}
                  {p.key === "links" && (
                    <LinksEditor
                      items={draft.links}
                      set={(links) => set({ links })}
                      limits={limits}
                      saved={saved.content.links}
                    />
                  )}
                  {p.key === "facts_hidden" && (
                    <FactsEditor
                      facts={saved.content.facts}
                      hidden={draft.facts_hidden}
                      set={(facts_hidden) => set({ facts_hidden })}
                    />
                  )}
                </PartCard>
              );
            })}
            <p className="text-small text-muted">
              Your words win: the engine never rewrites a part you edited.
            </p>
          </div>
          <div className="min-w-0 bg-surface-3 p-4 sm:p-6 lg:min-h-[calc(100vh-4rem)]">
            <div className="mb-3 text-label font-semibold tracking-wide text-muted uppercase">
              Preview · as {name} will see it
            </div>
            <PagePreview content={view.content} edited={view.edited} />
          </div>
        </fieldset>
      )}

      {previewing && view && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Preview"
          className="fixed inset-0 z-50 overflow-y-auto bg-surface-3"
        >
          <div className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-line bg-surface px-4 py-2.5">
            <div className="text-body font-semibold text-ink">
              Preview ·{" "}
              {down
                ? "this page is down"
                : saved?.live
                  ? "this page is live"
                  : "not public yet"}
              {saved?.published_at
                ? ` · published ${day(saved.published_at)}`
                : ""}
            </div>
            <Button variant="secondary" onClick={() => setPreviewing(false)}>
              Close preview
            </Button>
          </div>
          <div className="mx-auto max-w-3xl p-4 sm:p-8">
            <PagePreview content={view.content} edited={view.edited} />
          </div>
        </div>
      )}

      <ConfirmDialog
        open={leave.status === "blocked"}
        danger
        title="Leave without saving?"
        confirmLabel="Discard changes"
        onConfirm={() => (writeLocal(companyId, null), leave.proceed?.())}
        onCancel={() => leave.reset?.()}
      >
        Your changes to this page are not saved.
      </ConfirmDialog>
      <ConfirmDialog
        open={restoring}
        title="Go back to the engine's version?"
        confirmLabel="Use the engine's version"
        busy={save.isPending}
        onConfirm={() => save.mutate(true)}
        onCancel={() => setRestoring(false)}
      >
        Your edits to this page are replaced by the version the engine wrote.
        This cannot be undone.
      </ConfirmDialog>
    </div>
  );
}
