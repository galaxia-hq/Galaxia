// Where the list's views are drawn: the Sidebar's panel (the list, the rail), or a popup's page of its own (popup/: the
// hover card, a menu) -- where a menu opens inline, as a popup's page opens no popup, and what is open in it is told the
// panel that opened it.
let popupPage = false;
let told: (open: boolean) => void = () => {};
/** Whether this page is a popup's of the Sidebar's (`?popup=1`). */
export const inPopupPage = (): boolean => popupPage;
/** This page a popup's: `menuShown(open)` told as a menu opens in it, or shuts. */
export function setPopupPage(menuShown: (open: boolean) => void): void {
  popupPage = true;
  told = menuShown;
}
/** A menu opened in a popup's page, or shut. */
export const menuShown = (open: boolean): void => told(open);
