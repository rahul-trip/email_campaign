/**
 * Screen 72, Join with a code. State 1: type the code a workspace admin gave you and ask to join.
 * State 2: waiting for an admin, with the details of the request. The page asks the server again
 * every 15 seconds and opens the workspace once an admin lets the person in; a refusal is said in
 * plain words. The server has no way to withdraw a request, so the page offers none.
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { Hourglass } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ApiProblem, client, ok, type Schemas } from "../../api/client";
import { go, inWorkspace, rememberWorkspace, type Me } from "../../app/session";
import { Block, Button, ErrorState } from "../../ui/core";
import { Field } from "../../ui/form";
import { Notice } from "../../ui/Notice";
import { problemMessage, TextInput } from "../public/shared";
import { BackToWorkspaces, DetailRows, GetStartedFrame, shortWhen } from "./Frame";
import { poll } from "../../lib/poll";

type Request = Schemas["MyJoinRequestOut"];

const NONE: Request[] = [];

const newest = (list: Request[]) => [...list].sort((a, b) => b.created_at.localeCompare(a.created_at))[0];

function Waiting({ me, request }: { me: Me; request: Request }) {
  return (
    <section className="card space-y-6 p-6 sm:p-10" aria-live="polite">
      <span className="inline-flex min-h-7 items-center gap-1.5 rounded-full bg-working-soft px-3 text-small font-semibold text-working">
        <Hourglass className="size-4" aria-hidden />
        Waiting
      </span>
      <div>
        <h1 className="text-page font-semibold text-ink">Waiting for an admin to let you in</h1>
        <p className="mt-3 text-body-lg text-ink-2">
          You asked to join {request.workspace_name} on {shortWhen(request.created_at)}. You'll see the answer here and in your notifications, signed in as{" "}
          {me.user.email}. You can close this page.
        </p>
      </div>
      <DetailRows
        rows={[
          { label: "Workspace", value: request.workspace_name },
          { label: "Asked", value: shortWhen(request.created_at) },
          { label: "Answer", value: "Not yet" },
        ]}
      />
      <BackToWorkspaces />
    </section>
  );
}

function AskToJoin({ refused, onAsked }: { refused: Request | null; onAsked: () => void }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const join = useMutation({
    mutationFn: () => ok(client.POST("/api/me/join-requests", { body: { code: code.trim() } })),
    onSuccess: onAsked,
    onError: (problem) => {
      // Already asked: the waiting card is the answer, not an error under the field.
      if (problem instanceof ApiProblem && problem.code === "already_requested") return onAsked();
      if (problem instanceof ApiProblem && problem.code === "already_member") return go("/workspaces");
      setError(problemMessage(problem));
      input.current?.focus();
    },
  });
  return (
    <section className="card p-6 sm:p-10">
      <BackToWorkspaces />
      <h1 className="mt-4 text-page font-semibold text-ink">Join with a code</h1>
      <p className="mt-3 text-body-lg text-ink-2">Ask an admin of the workspace for its join code. They'll see your name and email and decide whether to let you in.</p>
      {refused && (
        <Notice tone="error" title={`${refused.workspace_name} didn't let you in`} className="mt-6">
          An admin there turned down your request of {shortWhen(refused.created_at)}. If you think that's a mistake, ask them, then try a new code.
        </Notice>
      )}
      <form
        noValidate
        className="mt-6 space-y-6"
        onSubmit={(event) => {
          event.preventDefault();
          if (!code.trim()) {
            setError("Type the join code an admin gave you.");
            input.current?.focus();
            return;
          }
          setError(null);
          join.mutate();
        }}
      >
        <Field label="Join code" hint="Codes are 8 letters and numbers. Spaces and dashes don't matter." error={error}>
          {(props) => (
            <TextInput
              {...props}
              ref={input}
              value={code}
              autoComplete="off"
              autoCapitalize="characters"
              spellCheck={false}
              onChange={(e) => {
                setCode(e.target.value);
                if (error) setError(null);
              }}
              className="mono min-h-12 text-body-lg tracking-widest uppercase"
            />
          )}
        </Field>
        <Button type="submit" variant="primary" busy={join.isPending} className="min-h-12 w-full">
          Ask to join
        </Button>
      </form>
    </section>
  );
}

export function JoinWithCode({ me }: { me: Me }) {
  const requests = useQuery({
    queryKey: ["join-requests"],
    queryFn: () => ok(client.GET("/api/me/join-requests")),
    ...poll.counts, // an admin may answer while this page is open
  });
  const [askAgain, setAskAgain] = useState(false);
  const seenPending = useRef(new Set<string>());
  const list = requests.data ?? NONE;
  const pending = newest(list.filter((r) => r.status === "pending"));
  const latest = list.length ? newest(list) : undefined;
  const refused = latest?.status === "rejected" ? latest : null;

  // A request this page saw waiting has been approved: open that workspace.
  useEffect(() => {
    for (const r of list) {
      if (r.status === "pending") seenPending.current.add(r.id);
      else if (r.status === "approved" && seenPending.current.has(r.id)) {
        void client.GET("/api/auth/me").then(({ data }) => {
          const found = data?.workspaces.find((w) => w.name === r.workspace_name && w.role);
          if (found) {
            rememberWorkspace(found.slug);
            go(inWorkspace(found.slug));
          } else go("/workspaces");
        });
        return;
      }
    }
  }, [list]);

  return (
    <GetStartedFrame me={me} title="Join with a code">
      {requests.isPending ? (
        <div role="status" aria-label="Loading" className="card space-y-4 p-10">
          <Block className="h-9 w-56" />
          <Block className="h-5 w-full" />
          <Block className="h-12 w-full" />
          <Block className="h-12 w-full" />
        </div>
      ) : requests.isError ? (
        <ErrorState title="We couldn't load your requests to join" onRetry={() => void requests.refetch()} />
      ) : pending && !askAgain ? (
        <div className="space-y-4">
          <Waiting me={me} request={pending} />
          <p className="text-center text-small text-ink-2">
            Got a code for a different workspace?{" "}
            <button type="button" onClick={() => setAskAgain(true)} className="font-medium text-primary underline-offset-2 hover:underline">
              Enter another code
            </button>
          </p>
        </div>
      ) : (
        <AskToJoin
          refused={refused}
          onAsked={() => {
            setAskAgain(false);
            void requests.refetch();
          }}
        />
      )}
    </GetStartedFrame>
  );
}
