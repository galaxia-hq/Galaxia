// THE APPS PAGE, as the page around it uses it (features/apps/apps-page.ts draws it in a tab's box;
// features/list/seen.ts asks an agent's requests): the page in React (catalog/AppsPage.tsx), its state in a store
// (catalog/store.ts), its dialogs in a box of their own on the page (catalog/Dialogs.tsx), so an agent's request is
// asked even with the Apps page not shown. Each a mount of the page's root (core/ui/mounts.tsx).
import { createElement } from "react";
import "./catalog.css";
import { mountIn, type Mount } from "../../core/ui/mounts";
import { AppsPage } from "./catalog/AppsPage";
import { Dialogs } from "./catalog/Dialogs";
import { askedByAgent, closeDialog, reload, select, useCatalog } from "./catalog/store";
import type { PageHooks } from "./catalog/types";

export { askedByAgent };
export type { AgentRequest, Broken, Catalog, CatalogApp, OnTask, PageHooks } from "./catalog/types";

// the page's mount: in a host of its own in the tab's box, which the page around it empties for another page (a new
// tab's) and hands back -- the host put back in it then, the root as it was
let page: { box: HTMLElement; host: HTMLElement; root: Mount } | null = null;
let dialogs: Mount | null = null;

/** The apps installed changed elsewhere (the home's `apps_version`): the page read again, if it is shown. */
export function appsMoved(): void {
  if (page?.box.isConnected && page.box.classList.contains("ap")) void reload();
}

/** The page drawn into `box` (the work area's box for a tab showing nothing), its apps read again. */
export function draw(box: HTMLElement, hooks: PageHooks): void {
  box.classList.add("ap");
  if (page?.box !== box) {
    page?.root.unmount();
    const host = Object.assign(document.createElement("div"), { className: "ap-host" });
    page = { box, host, root: mountIn(host) };
    page.root.render(createElement(AppsPage));
    useCatalog.setState({ q: "", sel: null, note: "", allTools: false });
  }
  if (page.host.parentElement !== box) box.append(page.host); // (beside the new tab's frame, hidden: never moved)
  useCatalog.setState({ hooks });
  if (!dialogs) {
    const host = Object.assign(document.createElement("div"), { className: "ap-dialogs" });
    document.body.append(host);
    dialogs = mountIn(host);
    dialogs.render(createElement(Dialogs));
  }
  void reload(true);
}

// Esc on the page shown: its details closed (a dialog or a menu open closes itself first: Radix's)
document.addEventListener("keydown", (ev) => {
  if (ev.key !== "Escape" || ev.defaultPrevented || !page?.box.isConnected || !page.box.classList.contains("ap"))
    return;
  if (closeDialog()) return;
  if (useCatalog.getState().sel) select(null);
});
