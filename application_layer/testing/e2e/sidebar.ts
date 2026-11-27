// The list of actors as a test reaches it: the Sidebar's (apps/sidebar, Galaxia's own app in the screen's side slot) --
// its frame in the list's column, its rows inside it; its popups -- the hover card, a menu, a start box -- each its own
// page in a frame the page places beside the column.
import type { Page } from "./pw";

/** The Sidebar's frame, in the list's column. */
export const SIDEBAR = "#slot-side > .app-pane[data-app=sidebar] > iframe";
/** What is in it: the list (`#agents`), the rail (`#rail`), its head's buttons. */
export const sidebar = (page: Page) => page.frameLocator(SIDEBAR);
/** Its rows: an actor's, a task's, an app's. */
export const sidebarRows = (page: Page) => sidebar(page).locator("#agents .agent");
/** Its popup open, once the page has placed it and it has grown in -- what a reader can press (the frame the page
 * keeps ready for the next is `.waiting`; one being placed, `.placing`, lets the pointer through; one growing in,
 * `.grow`, is not where it will be) -- and that popup's page. */
export const sidebarPopup = (page: Page) =>
  page.locator(".app-popup[data-app=sidebar]:not(.waiting):not(.placing):not(.grow)");
export const sidebarPopupPage = (page: Page) => sidebarPopup(page).frameLocator("iframe");
/** A row's hover card (its popup), a menu of the list's (its popup: an item is a `menuitem`), a start box. */
export const sidebarCard = (page: Page) => sidebarPopupPage(page).locator("#actor-card");
export const sidebarMenu = (page: Page) => sidebarPopupPage(page).locator(".br-menu");
export const sidebarBox = (page: Page) => sidebarPopupPage(page).locator(".start-box[role=dialog]");
