/**
 * Screen 71, Create a workspace: pick the kind (two radio cards, each with the badge the workspace
 * will carry), name it, and create it. The kind is permanent. The person becomes its admin and goes
 * straight to the workspace's setup.
 */
import { useMutation } from "@tanstack/react-query";
import { Briefcase, Building2 } from "lucide-react";
import { useId, useRef, useState, type ReactNode } from "react";
import { ApiProblem, client, ok } from "../../api/client";
import { go, inWorkspace, rememberWorkspace, type Me } from "../../app/session";
import { cx } from "../../lib/cx";
import { Button, buttonClass } from "../../ui/core";
import { Field } from "../../ui/form";
import { Notice } from "../../ui/Notice";
import { problemMessage, TextInput } from "../public/shared";
import { BackToWorkspaces, GetStartedFrame, KindBadge, type Kind } from "./Frame";

const KINDS: { kind: Kind; title: string; line: string; icon: ReactNode }[] = [
  {
    kind: "job_seeker",
    title: "I'm looking for a job",
    line: "Find companies that are hiring for what you do, research them, and write short intro notes to the person who'd hire you.",
    icon: <Briefcase className="size-5" aria-hidden />,
  },
  {
    kind: "seller",
    title: "I sell to companies",
    line: "Find companies that fit your ideal customer, find the decision-maker, and write outreach drafts you approve.",
    icon: <Building2 className="size-5" aria-hidden />,
  },
];

function KindCards({ value, onChange }: { value: Kind | null; onChange: (kind: Kind) => void }) {
  const id = useId();
  return (
    <fieldset className="min-w-0">
      <legend className="sr-only">What will this workspace do?</legend>
      <div className="grid gap-5 sm:grid-cols-2">
        {KINDS.map(({ kind, title, line, icon }) => {
          const chosen = value === kind;
          return (
            <label
              key={kind}
              className={cx(
                "relative flex cursor-pointer flex-col rounded-card border bg-surface p-7 transition-colors duration-150 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-primary",
                chosen ? "border-primary ring-1 ring-primary" : "border-line-strong hover:bg-surface-2",
              )}
            >
              <input
                type="radio"
                name="kind"
                value={kind}
                checked={chosen}
                onChange={() => onChange(kind)}
                aria-labelledby={`${id}-${kind}`}
                aria-describedby={`${id}-${kind}-line`}
                className="absolute inset-0 cursor-pointer opacity-0"
              />
              <span className="flex items-start justify-between">
                <span className="flex size-10 items-center justify-center rounded-lg bg-surface-2 text-ink">{icon}</span>
                <span aria-hidden className={cx("flex size-6 items-center justify-center rounded-full border-2", chosen ? "border-primary" : "border-faint")}>
                  {chosen && <span className="size-2.5 rounded-full bg-primary" />}
                </span>
              </span>
              <span id={`${id}-${kind}`} className="mt-5 text-title font-semibold text-ink">
                {title}
              </span>
              <span id={`${id}-${kind}-line`} className="mt-2 text-body-lg text-ink-2">
                {line}
              </span>
              <span className="mt-5">
                <KindBadge kind={kind} />
              </span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

export function CreateWorkspace({ me }: { me: Me }) {
  const [kind, setKind] = useState<Kind | null>(null); // nobody is put in a kind they did not pick
  const [name, setName] = useState("");
  const [nameError, setNameError] = useState<string | null>(null);
  const [kindError, setKindError] = useState(false);
  const nameRef = useRef<HTMLInputElement>(null);
  const create = useMutation({
    mutationFn: (chosen: Kind) => ok(client.POST("/api/me/workspaces", { body: { name: name.trim(), kind: chosen } })),
    onSuccess: (made) => {
      rememberWorkspace(made.slug);
      go(inWorkspace(made.slug, "/onboarding"));
    },
    onError: (error) => {
      // A refusal about the name belongs under the name field; what was typed stays.
      if (error instanceof ApiProblem && (error.status === 422 || error.field === "name" || error.fields.some((f) => f.field.endsWith("name")))) {
        setNameError(error.fields.find((f) => f.field.endsWith("name"))?.message ?? problemMessage(error));
        nameRef.current?.focus();
      }
    },
  });
  const nameRefused = nameError !== null;
  const label = kind === "job_seeker" ? "Create job search workspace" : kind === "seller" ? "Create customer search workspace" : "Create workspace";

  return (
    <GetStartedFrame me={me} title="Create a workspace" width="medium">
      <div>
        <BackToWorkspaces />
        <h1 className="mt-6 text-page font-semibold text-ink">Create a workspace</h1>
        <p className="mt-3 text-body-lg text-ink-2">
          What will this workspace do? Pick one. It can't be changed later: job searches and customer searches keep separate companies, people and mailboxes.
        </p>
        <form
          noValidate
          className="mt-8 space-y-7"
          onSubmit={(event) => {
            event.preventDefault();
            if (!kind) {
              setKindError(true);
              return;
            }
            if (!name.trim()) {
              setNameError("Give the workspace a name.");
              nameRef.current?.focus();
              return;
            }
            setNameError(null);
            create.mutate(kind);
          }}
        >
          <div>
            <KindCards
              value={kind}
              onChange={(chosen) => {
                setKind(chosen);
                setKindError(false);
                create.reset();
              }}
            />
            {kindError && (
              <p role="alert" className="mt-2 text-small text-error">
                Pick what this workspace will do.
              </p>
            )}
          </div>
          <Field label="Workspace name" hint="You can rename it in Settings." error={nameError}>
            {(props) => (
              <TextInput
                {...props}
                ref={nameRef}
                value={name}
                maxLength={200}
                autoComplete="off"
                placeholder={kind === "job_seeker" ? "For example: My job search" : kind === "seller" ? "For example: Northwind sales" : ""}
                onChange={(e) => {
                  setName(e.target.value);
                  if (nameError) setNameError(null);
                }}
                className="min-h-12 text-body-lg"
              />
            )}
          </Field>
          <Notice title="The kind is permanent. To do both, create two workspaces." />
          {create.isError && !nameRefused && <Notice tone="error" title="The workspace was not created">{problemMessage(create.error)}</Notice>}
          <div className="flex flex-wrap items-center justify-end gap-3">
            <a href="/workspaces" className={buttonClass("tertiary", "md")}>
              Cancel
            </a>
            <Button type="submit" variant="primary" busy={create.isPending} className="min-h-12 px-6">
              {label}
            </Button>
          </div>
        </form>
      </div>
    </GetStartedFrame>
  );
}
