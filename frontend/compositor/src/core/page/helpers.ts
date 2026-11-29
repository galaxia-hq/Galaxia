// What the layout reads of the page's own helpers, under one name (app/links/layout.ts hands it over as `helpers`):
// building nodes (dom.ts), its icons (icons.ts), each harness as the home describes it (harness.ts), an actor's avatar
// and how one at work is drawn (avatar.ts).
export { MAC, el } from "./dom";
export { ICONS, doneCheck, strokeIcon } from "./icons";
export { harnessBadge, harnessInfo, harnessLogo, harnessName, runnableNames, runsHere } from "./harness";
export { HUE_MAIN, bareAvatar, restDelay } from "./avatar";
