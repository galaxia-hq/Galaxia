// WHAT EACH FEATURE DOES FOR THE OTHERS: the calls one feature makes of another, typed here in the page's own terms
// (core/page/types.ts), since a feature imports only core/ (application_layer/server/DESIGN.md's Rules). Each part is filled whole
// by the feature it is named after (its provide.ts), as the page starts and before any feature starts (app/start.ts); a
// feature calls another's as `list.renderAgents()`, reading the part when it calls, never before. A test fills what it
// needs of a part itself (Object.assign).
//
// What a feature takes of the others that is not a call -- a module's namespace read as it changes, a view made of two
// features, a component -- is still handed down by the app (app/links/): the list's, the layout's and Chat's.

/** `part` filled with `given`, whole: what its feature does for the others. */
export function provide<T extends object>(part: T, given: T): void {
  Object.defineProperties(part, Object.getOwnPropertyDescriptors(given));
}

export { shell, type Shell } from "./shell";
export { list, type Keys, type List, type ListApp } from "./list";
export { layout, type Layout, type NewTabShown, type Shown, type StartPlace } from "./layout";
export { notify, type Notify } from "./notify";
export { chat, type Chat, type ChatViewDef, type ChatFeed, type AddedView, type AddedFeed } from "./chat";
export { terminal, type Terminal } from "./terminal";
export { details, type Details, type DetailsFeed } from "./details";
export { transcript, type Transcript, type Followed } from "./transcript";
export { settings, type Settings } from "./settings";
export { apps, type Apps } from "./apps";
export { galaxia, type PageGalaxia } from "./galaxia";
export {
  contributions,
  ITEM_DRAG,
  ITEM_TYPE,
  type Contributions,
  type Offered,
  type BadgeShown,
} from "./contributions";
