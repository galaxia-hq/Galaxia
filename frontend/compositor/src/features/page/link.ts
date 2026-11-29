// WHAT THE PAGE'S SHELL TAKES FROM THE FEATURES IT DRAWS: the page's own home (taken, read, what reads it drawn again),
// the panes and their tasks (each agent pane Chat's panel: features/layout/chat-frames.ts) and the apps -- which a
// feature's TypeScript may not import (application_layer/server/DESIGN.md's Rules): each the part that feature fills of
// the page's core (core/features/), typed there, read when called. (The list of actors is the Sidebar's: apps/sidebar.)
import { apps } from "../apps/provide";
import { home, layout } from "../layout/provide";

/** Each part of the page the shell takes, by the feature it comes from. */
export const link = { home, layout, apps };
