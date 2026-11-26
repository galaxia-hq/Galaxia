// The settings' "Notifications", under its buttons (#notify-leave, a mount of the page's root): with the computer's
// notifications on, why this browser shows none -- it has none, or the reader blocked them -- or, its leave not given
// yet, a button asking for it: through `galaxia.system.notify.leave`, the page's own to answer (`leaveAnswer`: the shim
// of core/api/page-shim.ts, until step 5a's page answers).
import { flushSync } from "react-dom";
import { create } from "zustand";
import { galaxia } from "../../core/features";
import { mountIn, type Mount } from "../../core/ui/mounts";

/** The computer's notifications wanted (`system`), and this browser's leave for them: "granted", "denied", "default"
 * (not asked yet), or "none" (a browser with none). */
interface LeaveState {
  system: boolean;
  leave: string;
}
const useLeave = create<LeaveState>()(() => ({ system: false, leave: "default" }));

/** This browser's leave as it is now. */
const leaveNow = (): string => ("Notification" in window ? Notification.permission : "none");

/** The page's answer to notify.leave: this browser's leave -- `ask`, asked of the reader first (from their click). */
export async function leaveAnswer(args: { ask?: unknown }): Promise<string> {
  if (args.ask && "Notification" in window && Notification.permission === "default")
    await Notification.requestPermission().catch(() => {});
  return leaveNow();
}

function Leave() {
  const { system, leave } = useLeave();
  if (!system || leave === "granted") return null;
  if (leave === "none") return <span className="cfg-note">This browser doesn't support notifications</span>;
  if (leave === "denied")
    return <span className="cfg-note">Blocked. Allow notifications in the browser's site settings.</span>;
  const asked = (leave: string) => useLeave.setState({ leave });
  return (
    <button
      type="button"
      onClick={() =>
        void galaxia.system.notify.leave({ ask: true }).then(
          (got) => asked(String(got)),
          () => asked(leaveNow()),
        )
      }
    >
      Allow notifications…
    </button>
  );
}

let root: { node: HTMLElement; root: Mount } | null = null;
/** The note drawn, at once, for the computer's notifications wanted or not (`system`). */
export function drawLeave(system: boolean): void {
  const node = document.getElementById("notify-leave");
  if (!node) return;
  if (root?.node !== node) {
    root = { node, root: mountIn(node) };
    const r = root.root;
    flushSync(() => r.render(<Leave />));
  }
  flushSync(() => useLeave.setState({ system, leave: leaveNow() }));
}
