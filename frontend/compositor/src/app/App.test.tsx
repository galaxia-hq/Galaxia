import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import { useChrome } from "../core/store/chrome";
import { mountIn } from "../core/ui/mounts";
import { App } from "./App";
import { render } from "./server";

// (the page's modules, which start.ts loads, are the page's: not loaded here)
vi.mock("./start", () => ({ startPage: () => {} }));

const initial = useChrome.getState();

describe("the App", () => {
  // the page's own parts, as the build draws them into index.html (server.tsx)
  beforeEach(() => {
    document.body.innerHTML = render();
    useChrome.setState(initial, true);
  });
  afterEach(() => {
    document.body.innerHTML = "";
  });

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

  it("draws into the page's own parts what changes: the logo's title, its menu once opened, the model's flag", () => {
    const parts = [...document.body.querySelectorAll("*")];
    const root = createRoot(document.createElement("div"));
    flushSync(() => root.render(<App start={() => {}} />));
    const button = document.getElementById("about-btn")!;
    expect(document.getElementById("about")).toBeNull(); // (the menu: drawn once first opened)
    flushSync(() => useChrome.setState({ live: "Live · updated 9:41 AM", noModel: true }));
    expect(button.title).toBe("Settings · Live · updated 9:41 AM");
    expect(document.getElementById("cfg-flag")!.hidden).toBe(false);
    flushSync(() => useChrome.setState({ about: true }));
    const about = document.getElementById("about")!;
    expect(about.parentElement!.className).toBe("about-wrap");
    expect(about.hidden).toBe(false);
    expect(button.getAttribute("aria-expanded")).toBe("true");
    expect(document.getElementById("live")!.textContent).toBe("Live · updated 9:41 AM");
    flushSync(() => useChrome.setState({ about: false }));
    expect(document.getElementById("about")!.hidden).toBe(true); // kept, hidden
    expect(button.getAttribute("aria-expanded")).toBe("false");
    expect(parts.every((n) => n.isConnected)).toBe(true); // what the build drew, kept as it was drawn
    root.unmount();
  });

  it("does what the modules set for the menu's buttons, and shows its picks and rows as the store says", () => {
    const acts = {
      earlier: vi.fn(),
      heed: vi.fn(),
      pause: vi.fn(),
      close: vi.fn(),
      settings: vi.fn(),
      groups: vi.fn(),
    };
    useChrome.setState({ about: true, acts, heed: { actors: true, system: false }, settings: true, paused: true });
    const root = createRoot(document.createElement("div"));
    flushSync(() => root.render(<App start={() => {}} />));
    const q = (s: string) => document.querySelector<HTMLButtonElement>(s)!;
    q('[data-earlier-pick="whole"]').click();
    q('[data-heed="system:on"]').click();
    q("#pause").click();
    q("#about-x").click();
    q("#open-settings").click();
    q("#manage-apps").click();
    expect(acts.earlier).toHaveBeenCalledWith("whole");
    expect(acts.heed).toHaveBeenCalledWith("system", true);
    expect(acts.pause).toHaveBeenCalledOnce();
    expect(acts.close).toHaveBeenCalledOnce();
    expect(acts.settings.mock.calls).toEqual([["general"], ["apps"]]);
    expect(q('[data-earlier-pick="messages"]').getAttribute("aria-pressed")).toBe("true");
    expect(q('[data-heed="actors:on"]').getAttribute("aria-pressed")).toBe("true");
    expect(q('[data-heed="system:off"]').getAttribute("aria-pressed")).toBe("true");
    expect(q("#pause").textContent).toBe("Resume");
    expect(q("#open-cfg").hidden).toBe(false);
    expect(q("#groups-cfg").hidden).toBe(true);
    root.unmount();
  });
});
