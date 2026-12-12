import { useMutation } from "@tanstack/react-query";
import { useRouterState } from "@tanstack/react-router";
import { Camera, Check, MessageSquare, Mic, Square, X } from "lucide-react";
import { useCallback, useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode, type Ref } from "react";
import { ApiProblem, client, ok, type Schemas } from "../api/client";
import { panelClass, useDismiss, type MenuProps } from "../app/menus";
import { useNav } from "../app/nav";
import { useCurrent } from "../app/session";
import { cx } from "../lib/cx";
import { hint } from "../lib/hints";
import { useMode } from "../mode/ModeContext";
import { buttonClass } from "../ui/core";
import { inputClass } from "../ui/form";
import { Sheet } from "../ui/phone";
import { Tooltip } from "../ui/Tooltip";
import { usePhone } from "../ui/usePhone";
import { chipsFor, inside, pageName } from "./chips";
import { collectContext, pagePath } from "./context";
import { Highlight, type Box } from "./Highlight";
import { capturePage, SKIP_ATTR } from "./screenshot";
import { speechAvailable, useSpeech } from "./speech";

/** The account menu and the command palette open the panel with this event, so they need no import of it. */
export const FEEDBACK_EVENT = "outbound:feedback";
export const openFeedback = () => window.dispatchEvent(new Event(FEEDBACK_EVENT));

const AUTO_CLOSE_MS = 4000;
const skip = { [SKIP_ATTR]: "" };

type Body = Omit<Schemas["FeedbackIn"], "page" | "context">;

/** A refusal in plain words: never the server's own text. */
function problemText(error: unknown): string {
  if (error instanceof ApiProblem) {
    if (error.status === 429) return "You've sent a lot just now. Try again in a few minutes.";
    if (error.status === 413) return "That picture is too big. Remove it and send your words.";
    if (error.code === "bad_screenshot") return "That picture could not be read. Remove it and send your words.";
    if (error.code === "feedback_empty") return "Pick a short reason or write a few words.";
  }
  return "We couldn't send that just now. Check your connection and try again.";
}

/**
 * The speech bubble in the top bar, beside the bell: quieter than the bell, with no badge. It opens a
 * 380px panel under it (the page behind stays as it is), or a bottom sheet on a phone. Shown to every
 * member of the workspace; the frame leaves it out for staff viewing a workspace read-only.
 */
export function FeedbackButton({ open, onOpen }: MenuProps) {
  const phone = usePhone();
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const close = useCallback(() => onOpen(false), [onOpen]);
  // Closing from inside (×, Escape, the timer) gives focus back to the icon; a click elsewhere leaves it there.
  const closeAndFocus = useCallback(() => {
    const within = root.current?.contains(document.activeElement);
    onOpen(false);
    if (within || !document.activeElement || document.activeElement === document.body) button.current?.focus();
  }, [onOpen]);
  useDismiss(root, open, close);
  return (
    <div ref={root} className="relative" {...skip}>
      <Tooltip text={hint("feedback")} disabled={open}>
        <button
          ref={button}
          type="button"
          data-testid="feedback-button"
          aria-haspopup="dialog"
          aria-expanded={open}
          aria-label="Send feedback"
          onClick={() => onOpen(!open)}
          className={cx("flex size-10 items-center justify-center rounded-full text-muted hover:bg-surface-2 hover:text-ink", open && "bg-surface-2 text-ink")}
        >
          <MessageSquare className="size-5" aria-hidden />
        </button>
      </Tooltip>
      {phone ? (
        <Sheet open={open} title="Send feedback" onClose={closeAndFocus}>
          {open && <Panel phone onClose={closeAndFocus} />}
        </Sheet>
      ) : (
        open && <Panel phone={false} onClose={closeAndFocus} />
      )}
    </div>
  );
}

type Stage = { at: "form" } | { at: "thanks"; chip: string } | { at: "done" };

function Panel({ phone, onClose }: { phone: boolean; onClose: () => void }) {
  const { workspace } = useCurrent();
  const { words } = useMode();
  const nav = useNav();
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const path = inside(pathname, workspace.slug);
  const page = pageName(path, words, nav);
  const chips = chipsFor(path);
  const titleId = useId();
  const box = useRef<HTMLDivElement>(null);
  const [stage, setStage] = useState<Stage>({ at: "form" });
  const [announce, setAnnounce] = useState("");
  const [hidden, setHidden] = useState(false);
  const [timing, setTiming] = useState(false);

  const send = useMutation({
    mutationFn: (body: Body) => ok(client.POST("/api/feedback", { body: { ...body, page: pagePath(), context: collectContext() } })),
  });
  const submit = (body: Body, next: Stage) =>
    send.mutate(body, {
      onSuccess: () => {
        setStage(next);
        setAnnounce(next.at === "thanks" ? `Thanks. Sent: ${next.chip}.` : "Thanks. Your feedback was sent.");
        setTiming(true);
        // The control that was pressed is gone: keep focus in the panel, without stopping the timer.
        window.requestAnimationFrame(() => box.current?.focus());
      },
    });

  // After sending, the panel closes by itself after four seconds unless the person types or focuses something.
  useEffect(() => {
    if (!timing) return;
    const timer = window.setTimeout(onClose, AUTO_CLOSE_MS);
    return () => window.clearTimeout(timer);
  }, [timing, stage, onClose]);
  const stopTimer = () => setTiming(false);

  const heading =
    stage.at === "form" ? "Send feedback" : stage.at === "thanks" ? "Thanks. Add a detail?" : "Thanks. We got it.";

  const body = (
    <div
      ref={box}
      tabIndex={-1}
      onFocus={(e) => {
        if (e.target !== e.currentTarget) stopTimer();
      }}
      onKeyDown={(e) => e.key.length === 1 && stopTimer()}
      className="relative space-y-3 focus:outline-none"
    >
      <p role="status" className="sr-only">{announce}</p>
      {phone && stage.at !== "form" && (
        <p className="flex items-center gap-2 text-body font-semibold text-ink">
          <Check className="size-4 text-good" aria-hidden />
          {heading}
        </p>
      )}
      {stage.at === "form" && (
        <>
          <div>
            <p className="mb-2 text-small text-muted">Tap one to send it now</p>
            <div className="flex flex-wrap gap-2">
              {chips.map((c) => (
                <button
                  key={c.label}
                  type="button"
                  disabled={send.isPending}
                  onClick={() => submit({ chip: c.label }, { at: "thanks", chip: c.label })}
                  className="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-line-strong bg-surface px-3 text-small font-medium text-ink transition-colors duration-150 hover:bg-surface-2 disabled:cursor-not-allowed disabled:opacity-50 pointer-coarse:min-h-11 max-sm:min-h-11"
                >
                  <c.icon className="size-4 text-ink-2" aria-hidden />
                  {c.label}
                </button>
              ))}
            </div>
          </div>
          <Composer
            key="form"
            phone={phone}
            autoFocus
            placeholder="What's wrong or what could be better?"
            submitLabel="Send"
            primary
            busy={send.isPending}
            onCapturing={setHidden}
            onSubmit={(text, shot, mark) => submit({ text, screenshot: shot, highlight: mark }, { at: "done" })}
          />
        </>
      )}
      {stage.at === "thanks" && (
        <>
          <p className="flex flex-wrap items-center gap-1.5 text-small text-ink-2">
            Sent:
            <span className="inline-flex items-center gap-1 rounded-full bg-good-soft px-2 py-0.5 font-semibold text-good">
              <Check className="size-3.5" aria-hidden />
              {stage.chip}
            </span>
            <span aria-hidden>·</span>
            {page} page
          </p>
          <Composer
            key="thanks"
            phone={phone}
            placeholder="Anything else? Optional"
            submitLabel="Add"
            busy={send.isPending}
            onCapturing={setHidden}
            onSubmit={(text, shot, mark) => submit({ chip: stage.chip, text, screenshot: shot, highlight: mark }, { at: "done" })}
          />
        </>
      )}
      {send.isError && (
        <p role="alert" className="text-small text-error">
          {problemText(send.error)}
        </p>
      )}
      {stage.at !== "done" && <p className="text-small text-muted">We include this page and its address so we can see it.</p>}
      {timing && <Countdown restartKey={stage.at} />}
      {timing && phone && <CountBar restartKey={stage.at} />}
    </div>
  );

  if (phone) return body;
  return (
    <div
      role="dialog"
      aria-labelledby={titleId}
      data-testid="feedback-panel"
      className={cx(panelClass, "animate-none right-0 w-[380px] max-w-[calc(100vw-2rem)] overflow-hidden", hidden && "invisible")}
    >
      <div className="flex items-start justify-between gap-3 px-5 pt-4 pb-2">
        <h2 id={titleId} className="flex items-center gap-2 text-heading font-semibold text-ink">
          {stage.at !== "form" && <Check className="size-4 text-good" aria-hidden />}
          {heading}
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close feedback"
          className="-mt-1 -mr-2 flex size-9 shrink-0 items-center justify-center rounded-full text-ink-2 hover:bg-surface-2 hover:text-ink"
        >
          <X className="size-4" aria-hidden />
        </button>
      </div>
      <div className="px-5 pb-4">{body}</div>
      {timing && <CountBar restartKey={stage.at} className="absolute inset-x-0 bottom-0" />}
    </div>
  );
}

/** "Closes in 4s", counting down. */
function Countdown({ restartKey }: { restartKey: string }) {
  const [left, setLeft] = useState(AUTO_CLOSE_MS / 1000);
  useEffect(() => {
    setLeft(AUTO_CLOSE_MS / 1000);
    const timer = window.setInterval(() => setLeft((s) => Math.max(0, s - 1)), 1000);
    return () => window.clearInterval(timer);
  }, [restartKey]);
  return <p className="text-right text-small text-muted" aria-hidden>Closes in {left}s</p>;
}

/** A thin bar that runs down over the four seconds before the panel closes. */
function CountBar({ restartKey, className }: { restartKey: string; className?: string }) {
  return (
    <span
      key={restartKey}
      aria-hidden
      data-testid="feedback-countdown"
      className={cx("block h-0.5 origin-left bg-primary", className)}
      style={{ animation: `countdown ${AUTO_CLOSE_MS}ms linear forwards` }}
    />
  );
}

/** The text box with its camera and mic, and the button that sends it. Enter sends; Shift+Enter makes a new line. */
function Composer({
  phone,
  autoFocus,
  placeholder,
  submitLabel,
  primary,
  busy,
  onSubmit,
  onCapturing,
}: {
  phone: boolean;
  autoFocus?: boolean;
  placeholder: string;
  submitLabel: string;
  primary?: boolean;
  busy: boolean;
  onSubmit: (text: string | undefined, screenshot: string | undefined, highlight: Box | undefined) => void;
  onCapturing: (on: boolean) => void;
}) {
  const [text, setText] = useState("");
  const [shot, setShot] = useState<string | null>(null);
  const [mark, setMark] = useState<Box | null>(null);
  const [shotFailed, setShotFailed] = useState(false);
  const [capturing, setCapturing] = useState(false);
  const area = useRef<HTMLTextAreaElement>(null);
  const camera = useRef<HTMLButtonElement>(null);
  const speech = useSpeech(setText);
  const canSpeak = speechAvailable();
  const ready = Boolean(text.trim() || shot) && !busy && !capturing;

  useEffect(() => {
    if (!autoFocus) return;
    // After the palette or the account menu closes, so their focus return does not take it back.
    const frame = window.requestAnimationFrame(() => area.current?.focus());
    return () => window.cancelAnimationFrame(frame);
  }, [autoFocus]);

  const go = () => {
    if (!ready) return;
    speech.stop();
    // The server needs a reason or words; a picture alone is sent with a short line saying so.
    const words = text.trim() || "See the picture.";
    onSubmit(words, shot ?? undefined, shot && mark && mark.w > 0 && mark.h > 0 ? mark : undefined);
  };
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      go();
    }
  };
  const capture = async () => {
    setShotFailed(false);
    setCapturing(true);
    onCapturing(true);
    // Let the panel disappear from the screen before the picture is taken.
    await new Promise((r) => window.requestAnimationFrame(() => window.requestAnimationFrame(r)));
    const url = await capturePage();
    onCapturing(false);
    setCapturing(false);
    if (url) {
      setShot(url);
      setMark(null);
    } else setShotFailed(true);
    camera.current?.focus();
  };

  return (
    <div className="space-y-3">
      <textarea
        ref={area}
        aria-label={placeholder}
        placeholder={placeholder}
        value={text}
        maxLength={4000}
        rows={3}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={onKey}
        className={cx(inputClass, "min-h-24 resize-none py-2 leading-relaxed")}
      />
      {shot && <Highlight src={shot} box={mark} onBox={setMark} onRemove={() => (setShot(null), setMark(null))} />}
      {shotFailed && <p className="text-small text-ink-2">The picture could not be taken. You can still send your words.</p>}
      {speech.listening && (
        <div role="status" className="flex items-center justify-between gap-3 rounded-lg bg-surface-2 px-3 py-2">
          <span className="flex items-center gap-2 text-small font-medium text-ink">
            <span aria-hidden className="pulse-dot size-2 rounded-full bg-error-dot" />
            Listening…
          </span>
          <button type="button" onClick={speech.stop} className={buttonClass("secondary", "sm")}>
            <Square className="size-3.5" aria-hidden />
            Stop
          </button>
        </div>
      )}
      {speech.failed && !speech.listening && <p className="text-small text-ink-2">The microphone did not start. You can type instead.</p>}
      <div className="flex items-center gap-1">
        {!phone && (
          <IconToggle
            refEl={camera}
            label={shot ? "Take the picture again" : "Add a picture of this page"}
            pressed={Boolean(shot)}
            busy={capturing}
            onClick={() => void capture()}
          >
            <Camera className="size-4.5" aria-hidden />
          </IconToggle>
        )}
        {canSpeak && (
          <IconToggle
            label={speech.listening ? "Stop speaking" : "Speak instead of typing"}
            pressed={speech.listening}
            onClick={() => (speech.listening ? speech.stop() : speech.start(text))}
          >
            <Mic className="size-4.5" aria-hidden />
          </IconToggle>
        )}
        <span className="flex-1" />
        {primary && <span className="hidden pr-2 text-small text-muted sm:inline">Enter to send</span>}
        <button
          type="button"
          data-testid="feedback-submit"
          onClick={go}
          disabled={!ready}
          className={buttonClass(primary && ready ? "primary" : "secondary")}
        >
          {busy ? "Sending…" : submitLabel}
        </button>
      </div>
      {speech.listening && <p className="text-small text-muted">Your browser's speech service may process the audio.</p>}
    </div>
  );
}

function IconToggle({ label, pressed, busy, onClick, children, refEl }: { label: string; pressed: boolean; busy?: boolean; onClick: () => void; children: ReactNode; refEl?: Ref<HTMLButtonElement> }) {
  return (
    <button
      ref={refEl}
      type="button"
      aria-label={label}
      aria-pressed={pressed}
      disabled={busy}
      onClick={onClick}
      className={cx(
        "flex size-10 items-center justify-center rounded-lg text-ink-2 hover:bg-surface-2 hover:text-ink disabled:opacity-50 pointer-coarse:size-11",
        pressed && "bg-surface-2 text-primary-on-soft",
      )}
    >
      {children}
    </button>
  );
}
