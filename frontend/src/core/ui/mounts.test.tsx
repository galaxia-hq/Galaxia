import { afterEach, describe, expect, it, vi } from "vitest";
import { useState } from "react";
import { flushSync } from "react-dom";
import { mountIn, mountsOpen, type Mount } from "./mounts";

// (rendered by the test files' own root: src/vitest.setup.tsx, as the App renders them in the page)

const opened: Mount[] = [];
const open = (node: Element, keep: Parameters<typeof mountIn>[1] = null) => {
  const m = mountIn(node, keep);
  opened.push(m);
  return m;
};
afterEach(() => {
  for (const m of opened.splice(0)) m.unmount();
  vi.useRealTimers();
  document.body.replaceChildren();
});

describe("a mount", () => {
  it("draws into its node at once inside flushSync, and again in place", () => {
    const node = document.createElement("div");
    const m = open(node);
    flushSync(() => m.render(<b>one</b>));
    expect(node.innerHTML).toBe("<b>one</b>");
    const b = node.firstChild;
    flushSync(() => m.render(<b>two</b>));
    expect(node.innerHTML).toBe("<b>two</b>");
    expect(node.firstChild).toBe(b); // changed in place, as a root's render did
  });

  it("draws on React's next draw outside flushSync, as a root's render did", async () => {
    const node = document.createElement("div");
    open(node).render(<i>later</i>);
    expect(node.innerHTML).toBe("");
    await vi.waitFor(() => expect(node.innerHTML).toBe("<i>later</i>"));
  });

  it("keeps what is drawn in it from one draw to the next, and its node's own nodes beside it", () => {
    const node = document.createElement("section");
    const theirs = document.createElement("p");
    node.append(theirs);
    function Count() {
      const [n, setN] = useState(0);
      return <button onClick={() => setN(n + 1)}>{n}</button>;
    }
    const m = open(node);
    flushSync(() => m.render(<Count />));
    document.body.append(node);
    node.querySelector("button")!.click();
    flushSync(() => m.render(<Count />));
    expect(node.querySelector("button")!.textContent).toBe("1"); // its state kept, its click heard
    expect(node.firstChild).toBe(theirs); // a portal: what was there stays
  });

  it("is emptied at once when unmounted, and others stay", () => {
    const a = document.createElement("div"),
      b = document.createElement("div");
    const ma = open(a),
      mb = open(b);
    flushSync(() => {
      ma.render("a");
      mb.render("b");
    });
    const before = mountsOpen();
    ma.unmount();
    expect(a.textContent).toBe("");
    expect(b.textContent).toBe("b");
    expect(mountsOpen()).toBe(before - 1);
  });

  it("that fails empties its node alone, and draws again once given something new", () => {
    const report = vi.fn(); // (jsdom has none: a browser's reports it as uncaught)
    vi.stubGlobal("reportError", report);
    const quiet = vi.spyOn(console, "error").mockImplementation(() => {});
    const bad = document.createElement("div"),
      good = document.createElement("div");
    const mb = open(bad),
      mg = open(good);
    function Boom(): never {
      throw new Error("boom");
    }
    flushSync(() => {
      mg.render("fine");
      mb.render(<Boom />);
    });
    expect(bad.textContent).toBe("");
    expect(good.textContent).toBe("fine");
    expect(report).toHaveBeenCalledOnce();
    flushSync(() => mb.render("back"));
    expect(bad.textContent).toBe("back");
    vi.unstubAllGlobals();
    quiet.mockRestore();
  });

  it("one hand-built code may drop is let go of off the page, but the newest of its kind", () => {
    vi.useFakeTimers();
    const nodes = [0, 1, 2, 3].map(() => document.createElement("div"));
    const ms = nodes.map((n) => open(n, { kind: "test", offPage: 2 }));
    flushSync(() => ms.forEach((m, i) => m.render(`n${i}`)));
    document.body.append(nodes[0]); // on the page: kept, however old
    vi.runAllTimers();
    expect(nodes.map((n) => n.textContent)).toEqual(["n0", "", "n2", "n3"]);
    // drawn again: drawn afresh into its node
    flushSync(() => ms[1].render("again"));
    expect(nodes[1].textContent).toBe("again");
  });
});
