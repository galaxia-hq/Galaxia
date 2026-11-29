import { describe, expect, it, vi } from "vitest";
import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import { mountIn } from "../core/ui/mounts";
import { App } from "./App";

// (the page's modules, which start.ts loads, are the page's: not loaded here)
vi.mock("./start", () => ({ startPage: () => {} }));

describe("the App", () => {
  it("starts the page once it is drawn, a moment after its effect, and draws the features' mounts", async () => {
    const start = vi.fn();
    const root = createRoot(document.createElement("div"));
    flushSync(() => root.render(<App start={start} />));
    expect(start).not.toHaveBeenCalled(); // not inside React's draw: what it draws at once is drawn then
    await Promise.resolve();
    expect(start).toHaveBeenCalledOnce();
    const node = document.createElement("div");
    flushSync(() => mountIn(node).render(<b>drawn</b>));
    expect(node.innerHTML).toBe("<b>drawn</b>"); // drawn once: by the App's root alone
    root.unmount();
    expect(node.innerHTML).toBe("<b>drawn</b>"); // (and by the test's own again, once the App is gone)
  });

  it("draws the page's own parts, as index.html held them: the top bar and its menu, the list's column, the work area", () => {
    const box = document.createElement("div");
    const root = createRoot(box);
    flushSync(() => root.render(<App start={() => {}} />));
    expect([...box.children].map((e) => e.className)).toEqual(["topbar", "layout"]);
    for (const id of ["about-btn", "about", "live", "pause", "tab-slot", "top-totals", "list-btns", "side-grip"])
      expect(box.querySelector(`#${id}`), id).not.toBeNull();
    expect(box.querySelector("#about")!.hasAttribute("hidden")).toBe(true);
    expect(box.querySelector(".brand-mark > svg.ag-logo")).not.toBeNull();
    const here = box.querySelector("#panes > #pane-here")!;
    expect([...here.querySelectorAll("[id]")].map((e) => e.id)).toEqual([
      "pane-head",
      "pane-who",
      "controls",
      "pane-close",
      "main",
    ]);
    root.unmount();
  });
});
