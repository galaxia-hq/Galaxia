// The sidebar's sticky header, with the new-folder and sidebar fold controls.
import { StrokeIcon } from "@galaxia/ui/Icon";
import type { ListHost } from "./host";
import { ListButtons } from "./ListButtons";

/** The key (its data-pop) of the head's "+" for an actor on its own, and of the box its menu's "Agent" opens
 * (frame/starts.ts's railNewBox). */
export const ALONE_NEW = "self:new";
export const ALONE_APP_NEW = "self:new-app";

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
      <span className="list-btns">
        <ListButtons info={host.listButtons()} host={host} />
      </span>
    </>
  );
}
