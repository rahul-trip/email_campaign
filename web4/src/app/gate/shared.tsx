/** The parts both gates use. */
import { Link } from "@tanstack/react-router";
import { useMode } from "../../mode/ModeContext";
import { buttonClass } from "../../ui/core";
import { Notice } from "../../ui/Notice";
import type { GateData } from "./useGate";

/** The one the engine works for, else the first: the one a save changes. */
export const existingOf = (data: GateData) => data.campaigns.find((c) => c.status === "active") ?? data.campaigns[0];

/** Saving does not switch a paused one on (as web3), so say where that is done. */
export function Paused({ name }: { name: string }) {
  const { words } = useMode();
  return (
    <Notice
      tone="warn"
      title={`${name} is paused`}
      className="mb-6"
      action={
        <Link to="/campaigns" className={buttonClass("secondary", "sm")}>
          Open {words.criteria}
        </Link>
      }
    >
      Switch it on to carry on. Saving here does not switch it on.
    </Notice>
  );
}
