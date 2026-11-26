// What Groups' derivations read (model/types.ts's Ctx): the home as its host has it now, the time, a group's apps --
// read when asked, so one object serves every draw.
import { host } from "./host";
import type { Ctx, Home } from "./model/types";

const NONE: Home = { merged: false, gatherers: [] };

export const CTX: Ctx = {
  get home() {
    return host().home() || NONE;
  },
  now: () => Date.now() / 1000,
  apps: (gname) => host().apps(gname),
};
