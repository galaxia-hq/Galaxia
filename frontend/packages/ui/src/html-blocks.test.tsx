// Live HTML in an agent's reply (html-blocks.ts): a closed ```html block marked, drawn only where asked (`live`), in a
// frame sandboxed with scripts but no origin of its own; its height taken only from its own frame; drawn again in a
// new theme; kept as its reply is drawn again. (jsdom runs no frame's page, has no IntersectionObserver -- a block is
// drawn at once -- and no moveBefore: stood in for where keeping is tested.)
import { act, cleanup, fireEvent, render } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { htmlFence, isLiveHtml, MAX_PX, MIN_PX, pageOf, SANDBOX, setKeeping, START_PX } from "./html-blocks";
import { Markdown } from "./Markdown";
import { markdownHtml, replyBlocksFrom } from "./md";
import { HARNESS_INFO, loadVendored } from "./testing";

beforeAll(() => {
  loadVendored();
  replyBlocksFrom(() => HARNESS_INFO);
});
afterEach(() => {
  cleanup();
  document.documentElement.dataset.theme = "dark";
});

const PAGE = '<div id="plot">a plot</div>\n<script>document.getElementById("plot").textContent = "drawn";</script>';
const REPLY = "Here it is:\n\n```html\n" + PAGE + "\n```\n";
const frameIn = (c: HTMLElement) => c.querySelector<HTMLIFrameElement>("iframe.md-html-frame");

/** moveBefore as a browser with it moves (keeping a frame's page there; here, only where it goes). */
function withMoveBefore(run: () => void): void {
  const proto = Element.prototype as unknown as { moveBefore?: (n: Node, c: Node | null) => void };
  const had = proto.moveBefore;
  proto.moveBefore = function (this: Element, n: Node, c: Node | null) {
    this.insertBefore(n, c);
  };
  try {
    run();
  } finally {
    if (had) proto.moveBefore = had;
    else delete proto.moveBefore;
  }
}

describe("a ```html block", () => {
  it("is marked to be drawn once it is closed; one still streaming in, or ```html source, is code", () => {
    const done = markdownHtml(REPLY) ?? "";
    expect(done).toContain('class="md-html"');
    expect(done).toContain(`data-html="${encodeURIComponent(PAGE)}"`);
    expect(markdownHtml("```html\n<div>half a pa") ?? "").not.toContain("md-html");
    const source = markdownHtml("```html source\n" + PAGE + "\n```") ?? "";
    expect(source).not.toContain("md-html");
    expect(source).toContain("code-box");
    expect(source).toContain("&lt;script&gt;"); // (its code, shown)
    expect(isLiveHtml("HTML")).toBe(true);
    expect(isLiveHtml("html source")).toBe(false);
    expect(isLiveHtml("xhtml")).toBe(false);
    expect(htmlFence("  \n", "```html\n  \n```")).not.toContain("md-html");
  });

  it("is code wherever a box isn't an agent's reply", () => {
    const { container } = render(<Markdown text={REPLY} />);
    expect(frameIn(container)).toBeNull();
    expect(container.querySelector(".md-html .code-box")).not.toBeNull();
  });

  it("in an agent's reply, is a page in a frame: scripts run, but on no origin of its own", () => {
    const { container } = render(<Markdown text={REPLY} live />);
    const f = frameIn(container)!;
    expect(f).not.toBeNull();
    expect(f.getAttribute("sandbox")).toBe(SANDBOX);
    expect(SANDBOX.split(" ").sort()).toEqual(["allow-popups", "allow-popups-to-escape-sandbox", "allow-scripts"]);
    expect(f.getAttribute("allow")).toBeNull();
    expect(f.style.height).toBe(`${START_PX}px`);
    expect(f.srcdoc).toContain(PAGE);
    expect(f.srcdoc).toContain('<html data-theme="dark">');
    expect(f.srcdoc.indexOf('<base target="_blank">')).toBeLessThan(f.srcdoc.indexOf(PAGE));
    expect(f.style.colorScheme).toBe("dark");
  });

  it("flips to its code and back", () => {
    const { container } = render(<Markdown text={REPLY} live />);
    const block = container.querySelector<HTMLElement>(".md-html")!;
    const b = block.querySelector<HTMLButtonElement>(".md-html-flip")!;
    expect(b.textContent).toBe("Source");
    fireEvent.click(b);
    expect(block.classList.contains("show-source")).toBe(true);
    expect(b.textContent).toBe("Page");
    fireEvent.click(b);
    expect(block.classList.contains("show-source")).toBe(false);
  });

  it("takes its height only from its own frame, clamped", () => {
    const { container } = render(<Markdown text={REPLY} live />);
    const f = frameIn(container)!;
    const say = (height: unknown, source: MessageEventSource | null) =>
      window.dispatchEvent(new MessageEvent("message", { data: { said: "galaxia-html-height", height }, source }));
    say(321, f.contentWindow);
    expect(f.style.height).toBe("321px");
    say(5, f.contentWindow);
    expect(f.style.height).toBe(`${MIN_PX}px`);
    say(1e9, f.contentWindow);
    expect(f.style.height).toBe(`${MAX_PX}px`);
    say(200, window); // (another window's)
    say("200", f.contentWindow); // (not a number)
    expect(f.style.height).toBe(`${MAX_PX}px`);
  });

  it("is drawn again in the theme's colours when the theme changes", async () => {
    const { container } = render(<Markdown text={REPLY} live />);
    const f = frameIn(container)!;
    expect(f.srcdoc).toContain('data-theme="dark"');
    document.documentElement.dataset.theme = "light";
    await act(async () => {
      await new Promise((r) => setTimeout(r, 0)); // (the MutationObserver's turn)
    });
    expect(f.srcdoc).toContain('<html data-theme="light">');
    expect(f.srcdoc).toContain(":root{color-scheme:light}");
    expect(f.style.colorScheme).toBe("light");
  });

  it("keeps its frame as its reply streams on after it", () => {
    withMoveBefore(() => {
      const { container, rerender } = render(<Markdown text={REPLY} live />);
      const f = frameIn(container)!;
      rerender(<Markdown text={REPLY + "\nAnd **more** after it."} live />);
      expect(frameIn(container)).toBe(f); // (the same frame: its page not loaded again)
      expect(container.textContent).toContain("more after it");
      rerender(<Markdown text={"Another reply, no page in it."} live />);
      expect(frameIn(container)).toBeNull();
    });
  });

  it("without moveBefore, is drawn anew as its reply streams on", () => {
    const { container, rerender } = render(<Markdown text={REPLY} live />);
    const f = frameIn(container)!;
    rerender(<Markdown text={REPLY + "\nMore."} live />);
    const g = frameIn(container)!;
    expect(g).not.toBeNull();
    expect(g).not.toBe(f);
    expect(g.srcdoc).toContain(PAGE);
  });

  it("set by setKeeping: two blocks of the same page each keep one frame", () => {
    withMoveBefore(() => {
      const holder = document.createElement("div");
      const box = document.createElement("div");
      holder.append(box);
      document.body.append(holder);
      const two = (markdownHtml(REPLY + "\n" + REPLY) ?? "").trim();
      box.innerHTML = two;
      for (const el of box.querySelectorAll<HTMLElement>(".md-html")) {
        el.dataset.asked = "1";
        el.classList.add("is-drawn");
        el.prepend(document.createElement("iframe"));
      }
      const before = [...box.querySelectorAll("iframe")];
      setKeeping(box, two + "<p>after</p>");
      const after = [...box.querySelectorAll("iframe")];
      expect(after).toEqual(before);
      expect(holder.children.length).toBe(1); // (what held them gone)
    });
  });
});

describe("the page a block is drawn as", () => {
  it("is told Chat's look, nothing in it able to close its style", () => {
    const p = pageOf("<p>x</p>", {
      theme: "light",
      color: "rgb(1, 2, 3)",
      font: '"Inter</style><script>", sans-serif',
    });
    expect(p.startsWith('<!doctype html><html data-theme="light">')).toBe(true);
    expect(p).toContain("color:rgb(1, 2, 3)");
    expect(p).not.toContain("Inter</style>");
    expect(p.endsWith("<p>x</p>")).toBe(true);
  });
});
