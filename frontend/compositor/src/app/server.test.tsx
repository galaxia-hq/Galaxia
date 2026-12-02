// What the page's build draws into index.html (server.tsx, vite.config.ts's chromeInHtml): the page's own parts, by the
// ids and classes the page's modules and the App find them by.
import { describe, expect, it } from "vitest";
import { render } from "./server";

describe("the page's own parts, as its build draws them", () => {
  it("holds each part the page's modules and the App draw into", () => {
    const box = document.createElement("div");
    box.innerHTML = render();
    expect([...box.children].map((e) => e.className)).toEqual(["topbar", "layout"]);
    for (const id of ["topbar", "about-btn", "cfg-flag", "top-full", "top-totals", "tab-slot", "top-status"])
      expect(box.querySelector(`#${id}`), id).not.toBeNull();
    for (const id of ["list-btns", "side-grip", "top-row", "panes", "pane-here", "pane-head", "pane-close", "main"])
      expect(box.querySelector(`#${id}`), id).not.toBeNull();
    expect(box.querySelector(".about-wrap > #about-btn .brand-mark > svg.ag-logo")).not.toBeNull();
    expect(box.querySelector(".side > .list-top > #list-btns")).not.toBeNull();
    expect([...box.querySelector(".side")!.children].map((e) => e.className)).toEqual([
      "list-top",
      "side-grip",
      "rail-grip",
    ]);
    expect([...box.querySelector(".layout")!.children].map((e) => e.className)).toEqual(["side", "list-edge", "work"]);
    const here = box.querySelector("#panes > #pane-here")!;
    expect([...here.querySelectorAll("[id]")].map((e) => e.id)).toEqual([
      "pane-head",
      "pane-who",
      "controls",
      "pane-close",
      "main",
    ]);
    expect([...box.querySelector(".work")!.children].map((e) => e.className)).toEqual([
      "lay-well",
      "top-row",
      "panes",
      "lay-strips",
      "lay-cards",
      "lay-empty",
      "lay-bars",
    ]); // (the work area's own parts, which features/layout/work.ts and place.ts find)
    expect(box.querySelector("#about")).toBeNull(); // (the logo's menu: the App's, once opened)
  });
});
