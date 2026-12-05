// THE LIST'S HEAD, held at its top as it scrolls: its title; the place to drop what is dragged outside every group
// (shown while such a drag goes on, in the home's one database); a new group, an actor on its own and the coordinator
// agent over everything (none in a snapshot); the list's own buttons. A gatherer or a folder of gatherers dropped on it
// goes to the list's top (AgentList.tsx's drops).
import { StrokeIcon } from "@galaxia/ui/Icon";
import type { ListHost } from "./host";
import { ListButtons } from "./ListButtons";
import { PlusMenu } from "./Menus";
import { CrewButton, OutsideDrop } from "./Parts";

/** The key (its data-pop) of the head's "+" for an actor on its own, and of the box its menu's "Agent" opens
 * (frame/starts.ts's railNewBox). */
export const ALONE_NEW = "self:new";

export function HeadParts({ host, merged }: { host: ListHost; merged: boolean }) {
  const snap = host.snapshot;
  return (
    <>
      <h2>Agents</h2>
      {snap || !merged ? null : <OutsideDrop can={host.outsideCan} drop={host.outsideDrop} />}
      {snap ? null : (
        <button className="gf-new" type="button" title="New folder" aria-label="New folder" onClick={host.newGroup}>
          <StrokeIcon d={host.iconPath("folderNew")} size={15} />
        </button>
      )}
      <AlonePlus host={host} />
      {snap || !merged ? null : <CrewButton host={host} g={null} node="all" />}
      <span className="list-btns">
        <ListButtons info={host.listButtons()} host={host} />
      </span>
    </>
  );
}

/** An actor on its own from its start: a "+" as a group's or a folder's (Menus.tsx's PlusMenu) -- its menu's "Agent"
 * line, a harness and a machine picked on it, opening the box for the directory it works in (group-moves.ts's
 * aloneMenu); none can start: its title says why. */
function AlonePlus({ host }: { host: ListHost }) {
  return <PlusMenu host={host} menu={host.aloneMenu} opening={host.aloneOpening} cls="alone-new" />;
}
