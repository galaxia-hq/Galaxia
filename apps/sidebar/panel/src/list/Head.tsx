// The Apps header and the sidebar's fold controls.
import type { ReactNode } from "react";
import type { ListHost } from "./host";
import { ListButtons } from "./ListButtons";

/** The key (its data-pop) of the head's "+" for an actor on its own, and of the box its menu's "Agent" opens
 * (frame/starts.ts's railNewBox). */
export const ALONE_NEW = "self:new";
export const ALONE_APP_NEW = "self:new-app";

export function HeadParts({ host, children }: { host: ListHost; children?: ReactNode }) {
  return (
    <>
      <h2 className="vh">Apps and agents</h2>
      {children}
      <span className="list-btns">
        <ListButtons info={host.listButtons()} host={host} />
      </span>
    </>
  );
}
