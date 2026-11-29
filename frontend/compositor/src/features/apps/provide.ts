// What the apps' host does for the other features: the apps found read (again), whether they have been read once
// (Chat's among them: what draws the agents' panes), the app drawing a place of the screen's own (its `[panel] slot`).
import { inSlot, load, readYet } from "./host";

// (each a call made as it is when called: a module of an import cycle may not have run yet when this one does)
export const apps = {
  load: (gatherer?: string) => load(gatherer),
  readYet: () => readYet(),
  inSlot: (slot: string) => inSlot(slot),
};
