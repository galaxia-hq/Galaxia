// WHAT THE PAGE'S SHELL TAKES FROM THE FEATURES IT DRAWS: the list, the panes and their tasks, Chat and its views, the
// terminal, Details, the Transcript, ag's settings and the apps -- which a feature's TypeScript may not import
// (application_layer/dashboard/DESIGN.md's Rules): each the part that feature fills of the page's core (core/features/), typed there,
// read when called.
import { apps, chat, details, layout, list, settings, terminal, transcript } from "../../core/features";

/** Each part of the page the shell takes, by the feature it comes from. */
export const link = { list, layout, chat, terminal, details, transcript, settings, apps };
