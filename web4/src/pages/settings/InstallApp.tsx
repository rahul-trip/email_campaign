/**
 * Settings → Name & look: Outbound as an app on this device. Shown only where it can be done or is
 * done: the browser offers to install (Chrome, Edge, Android), an iPhone or iPad (Add to Home
 * Screen by hand), or Outbound is already open as the app. Elsewhere (Safari on a Mac, Firefox)
 * there is nothing to offer, so there is no panel.
 */
import { Share } from "lucide-react";
import { useSyncExternalStore } from "react";
import { canInstall, isIos, isStandalone, justInstalled, onInstallChange, promptInstall } from "../../lib/pwa";
import { Button } from "../../ui/core";
import { useToast } from "../../ui/overlay";
import { Panel, SettingRow } from "./parts";

type State = "offer" | "ios" | "installed" | "using" | "none";

function current(): State {
  if (isStandalone()) return "using";
  if (justInstalled()) return "installed";
  if (canInstall()) return "offer";
  if (isIos()) return "ios";
  return "none";
}

export function InstallApp() {
  const state = useSyncExternalStore(onInstallChange, current);
  const toast = useToast();
  if (state === "none") return null;
  if (state === "using" || state === "installed")
    return (
      <Panel
        title="Outbound app"
        subtitle={state === "using" ? "You are using the installed app. It updates by itself." : "Installed. Open Outbound from your home screen or dock."}
      />
    );
  const install = () =>
    void promptInstall().catch(() => toast({ message: "Your browser did not open the install window. Try again later." }));
  return (
    <Panel title="Outbound app" subtitle="For this device only.">
      {state === "offer" ? (
        <SettingRow title="Install on this device" hint="Opens in its own window, from your home screen or dock. Same account.">
          <Button onClick={install}>Install app</Button>
        </SettingRow>
      ) : (
        <div>
          <div className="text-body font-semibold text-ink">Add to your Home Screen</div>
          <p className="mt-0.5 text-small text-muted">Opens full screen, like an app. Same account.</p>
          <ol className="mt-3 space-y-2 text-body text-ink-2">
            <li className="flex items-center gap-2">
              <span aria-hidden className="tnum flex size-6 shrink-0 items-center justify-center rounded-full bg-surface-2 text-small font-semibold text-ink">
                1
              </span>
              <span>
                Tap <Share className="inline size-4 align-[-2px] text-ink" aria-hidden /> <strong className="font-semibold text-ink">Share</strong> in Safari.
              </span>
            </li>
            <li className="flex items-center gap-2">
              <span aria-hidden className="tnum flex size-6 shrink-0 items-center justify-center rounded-full bg-surface-2 text-small font-semibold text-ink">
                2
              </span>
              <span>
                Choose <strong className="font-semibold text-ink">Add to Home Screen</strong>.
              </span>
            </li>
          </ol>
        </div>
      )}
    </Panel>
  );
}
