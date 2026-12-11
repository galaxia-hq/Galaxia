// THE LIST'S HEAD, held at its top as it scrolls: its title (DESIGN.md 44.8: for a screen reader only, its parts --
// Apps, Agents -- titled under it); a new folder at the list's top, and "+" -- what starts at
// the top (in the start group), the coordinator agent over everything (none in a snapshot); the list's own buttons. What
// is dragged dropped on it is filed at the list's top (AgentList.tsx's drops).
import { StrokeIcon } from "@galaxia/ui/Icon";
import type { ListHost } from "./host";
import { ListButtons } from "./ListButtons";
import { PlusMenu } from "./Menus";

/** The key (its data-pop) of the head's "+" for an actor on its own, and of the box its menu's "Agent" opens
 * (frame/starts.ts's railNewBox). */
export const ALONE_NEW = "self:new";

export function HeadParts({ host }: { host: ListHost; merged: boolean }) {
  const snap = host.snapshot;
  return (
    <>
      <h2 className="vh">Apps and agents</h2>
      {snap ? null : (
        <button className="gf-new" type="button" title="New folder" aria-label="New folder" onClick={host.newFolder}>
          <StrokeIcon d={host.iconPath("folderNew")} size={15} />
        </button>
      )}
      <AlonePlus host={host} />
      <span className="list-btns">
        <ListButtons info={host.listButtons()} host={host} />
      </span>
    </>
  );
}

/** What starts at the list's top: a "+" as a folder's (Menus.tsx's PlusMenu) -- the start group's "+", its coordinator
 * agent's line the one over everything; with the start group on its own, its menu's "Agent" line opening the box for
 * the directory an actor on its own works in (group-moves.ts's aloneMenu); none can start: its title says why. */
function AlonePlus({ host }: { host: ListHost }) {
  return <PlusMenu host={host} menu={host.aloneMenu} opening={host.aloneOpening} cls="alone-new" />;
}
