// What the apps' host does for the other features: the apps found read (again), whether they have been read once
// (Chat's among them: what draws the agents' panes), the app drawing a place of the screen's own (its `[panel] slot`).
import { inSlot, load, readYet } from "./host";

export const apps = {
  load: (gatherer?: string) => load(gatherer),
  readYet,
  inSlot: (slot: string) => inSlot(slot),
};
