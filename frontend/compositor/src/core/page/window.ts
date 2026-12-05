// WHAT THIS PAGE SHOWS, if it is the page of a window of its own (DESIGN.md, step 29: its address says,
// `?window=<spec>`; core/model/layout-window.ts): read once, as the page loads -- the layout's store keeps its layout
// in that window's own storage, the layout's features show its item alone, and the page is never a phone's there.
import { specIn, type WindowSpec } from "../model/layout-window";

export const windowSpecHere: WindowSpec | null = (() => {
  try {
    return typeof location === "undefined" ? null : specIn(location.search);
  } catch {
    return null;
  }
})();
