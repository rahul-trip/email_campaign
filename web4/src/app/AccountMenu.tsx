import { clearCaches } from "../lib/pwa";
import { useMutation } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Compass, LogOut, MessageSquare, MessageSquareText, ShieldCheck, UserRound } from "lucide-react";
import { useCallback, useRef } from "react";
import { client } from "../api/client";
import { recordNudge, useChatAppsNew } from "../lib/chatApps";
import { cx } from "../lib/cx";
import { useTheme, type Theme } from "../lib/theme";
import { initials, panelClass, useDismiss, type MenuProps } from "./menus";
import { go, isViewing, useCurrent } from "./session";
import { openFeedback } from "../feedback/Feedback";
import { startTour } from "../tour/start";
import { NewChip } from "../ui/NewChip";

const THEMES: { value: Theme; label: string }[] = [
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
  { value: "system", label: "System" },
];

/** Light, dark, or the computer's own setting, as a three-part switch. */
function ThemeSwitch() {
  const [theme, setTheme] = useTheme();
  return (
    <div role="radiogroup" aria-label="Theme" className="inline-flex rounded-lg border border-line bg-surface-2 p-0.5">
      {THEMES.map((t) => (
        <button
          key={t.value}
          type="button"
          role="radio"
          aria-checked={theme === t.value}
          onClick={() => setTheme(t.value)}
          className={cx(
            "min-h-8 rounded-md px-2.5 text-small font-medium",
            theme === t.value ? "bg-surface text-ink shadow-1" : "text-muted hover:text-ink",
          )}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}

const row = "flex min-h-11 w-full items-center gap-3 rounded-lg px-3 text-left text-body text-ink hover:bg-surface-2";

/** The admin's way to Settings → Chat apps, with a "New" label while it is new to them. Mounted only while the menu is open. */
function ConnectChatApp({ onClick }: { onClick: () => void }) {
  const fresh = useChatAppsNew();
  return (
    <Link
      to="/settings"
      search={{ tab: "chat" } as never}
      role="menuitem"
      onClick={() => {
        if (fresh) recordNudge("account_menu");
        onClick();
      }}
      className={row}
    >
      <MessageSquare className="size-4 text-ink-2" aria-hidden />
      <span className="flex-1">Connect a chat app</span>
      {fresh && <NewChip />}
    </Link>
  );
}

/** The signed-in person's initials: their account, the theme, the admin console for staff, and sign out. */
export function AccountMenu({ open, onOpen }: MenuProps) {
  const { me, workspace } = useCurrent();
  // Only a workspace admin can connect an app; everyone else is shown how it works.
  const admin = workspace.role === "admin";
  const root = useRef<HTMLDivElement>(null);
  const close = useCallback(() => onOpen(false), [onOpen]);
  useDismiss(root, open, close);
  const signOut = useMutation({ mutationFn: () => client.POST("/api/auth/logout"), onSuccess: () => { void clearCaches(); go("/sign-in"); } });
  const name = me.user.name || me.user.email;
  return (
    <div ref={root} className="relative">
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Account: ${name}`}
        data-tour="account-menu"
        onClick={() => onOpen(!open)}
        className="flex size-10 items-center justify-center rounded-full bg-primary text-small font-semibold text-primary-ink hover:bg-primary-hover"
      >
        {initials(name)}
      </button>
      {open && (
        <div role="menu" aria-label="Account" className={cx(panelClass, "right-0 w-[min(20rem,calc(100vw-2rem))]")}>
          <div className="border-b border-line px-4 py-3.5">
            <div className="truncate text-heading font-semibold text-ink">{name}</div>
            <div className="truncate text-small text-muted">{me.user.email}</div>
          </div>
          <div className="p-1.5">
            <Link to="/settings" search={{ tab: "account" } as never} role="menuitem" onClick={close} className={row}>
              <UserRound className="size-4 text-ink-2" aria-hidden />
              Your account
            </Link>
            <button
              type="button"
              role="menuitem"
              onClick={() => {
                close();
                startTour();
              }}
              className={row}
            >
              <Compass className="size-4 text-ink-2" aria-hidden />
              Take the tour
            </button>
            {!isViewing(workspace) && (
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  close();
                  openFeedback();
                }}
                className={row}
              >
                <MessageSquareText className="size-4 text-ink-2" aria-hidden />
                Send feedback
              </button>
            )}
            {admin ? (
              <ConnectChatApp onClick={close} />
            ) : (
              <a href="/help/chat-apps" target="_blank" rel="noopener noreferrer" role="menuitem" onClick={close} className={row}>
                <MessageSquare className="size-4 text-ink-2" aria-hidden />
                Use Outbound from a chat app
                <span className="sr-only"> (opens in a new tab)</span>
              </a>
            )}
            <div className="flex min-h-12 items-center justify-between gap-3 px-3">
              <span className="text-body text-ink">Theme</span>
              <ThemeSwitch />
            </div>
            {me.user.platform_role && (
              <a href="/admin" role="menuitem" className={row}>
                <ShieldCheck className="size-4 text-ink-2" aria-hidden />
                <span className="flex-1">Admin console</span>
                <span className="rounded-md bg-surface-3 px-1.5 py-0.5 text-label font-semibold text-ink-2">Staff</span>
              </a>
            )}
          </div>
          <div className="border-t border-line p-1.5">
            <button type="button" role="menuitem" onClick={() => signOut.mutate()} disabled={signOut.isPending} className={cx(row, "disabled:opacity-50")}>
              <LogOut className="size-4 text-ink-2" aria-hidden />
              {signOut.isPending ? "Signing out…" : "Sign out"}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
