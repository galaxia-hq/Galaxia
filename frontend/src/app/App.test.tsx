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
});
