// Markdown's own fixes (md.ts): raw HTML shown as written but for a few bare tags that only shape text, a GitHub alert
// drawn as a callout, strikethrough only between double tildes; and diagrams (diagrams.ts) -- one drawn in text kept
// whole, one in Mermaid drawn once its block is closed (Mermaid stood in for here: jsdom lays nothing out).
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { drawDiagrams, isTextDiagram, mermaidFence, setMermaidLoader } from "./diagrams";
import { alerts, markdownHtml, rawHtml, replyBlocksFrom } from "./md";
import { HARNESS_INFO, loadVendored } from "./testing";

beforeAll(() => {
  loadVendored();
  replyBlocksFrom(() => HARNESS_INFO);
});
afterEach(() => document.body.replaceChildren());

const html = (t: string) => markdownHtml(t) ?? "";

describe("raw HTML in a message", () => {
  it("keeps the bare tags that shape text, and nothing else", () => {
    expect(rawHtml("<br>")).toBe("<br>");
    expect(rawHtml("<BR/>")).toBe("<br>");
    expect(rawHtml("<kbd>")).toBe("<kbd>");
    expect(rawHtml("</kbd>")).toBe("</kbd>");
    expect(rawHtml("<details open>\n<summary>More</summary>\n")).toBe("<details open>\n<summary>More</summary>\n");
    expect(rawHtml('<img src=x onerror="alert(1)">')).toBe("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;");
    expect(rawHtml("<kbd onclick='x'>")).toBe("&lt;kbd onclick=&#39;x&#39;&gt;");
    expect(rawHtml("<summary open>")).toBe("&lt;summary open&gt;");
    expect(rawHtml("</br>")).toBe("&lt;/br&gt;");
    expect(rawHtml("<script>alert(1)</script>")).toBe("&lt;script&gt;alert(1)&lt;/script&gt;");
  });

  it("draws a line break in a table's cell, a key, a sub- and superscript, a part folded away", () => {
    const table = html("| a | b |\n|---|---|\n| one<br>two | 3 |");
    expect(table).toContain("<td>one<br>two</td>");
    expect(html("Press <kbd>Ctrl</kbd>+<kbd>C</kbd>.")).toContain("<kbd>Ctrl</kbd>+<kbd>C</kbd>");
    expect(html("H<sub>2</sub>O and x<sup>2</sup>")).toContain("H<sub>2</sub>O and x<sup>2</sup>");
    const folded = html("<details>\n<summary>Click</summary>\n\nHidden **text**.\n\n</details>");
    expect(folded).toMatch(/<details>\s*<summary>Click<\/summary>[\s\S]*<strong>text<\/strong>[\s\S]*<\/details>/);
  });

  it("still shows any other tag as written", () => {
    expect(html("a <div class=x>b</div> c")).toContain("&lt;div class=x&gt;b&lt;/div&gt;");
    expect(html('<a href="https://x.y">x</a>')).not.toContain("<a ");
    expect(html("<img src=x onerror=alert(1)>")).not.toContain("<img");
  });
});

describe("a GitHub alert", () => {
  it("is a callout headed by its kind", () => {
    const got = html("> [!NOTE]\n> Read this first.");
    expect(got).toContain(
      '<blockquote class="md-alert md-alert-note"><p class="md-alert-title">Note</p><p>Read this first.',
    );
    for (const [kind, title] of [
      ["TIP", "Tip"],
      ["IMPORTANT", "Important"],
      ["WARNING", "Warning"],
      ["CAUTION", "Caution"],
    ])
      expect(html(`> [!${kind}]\n> x`)).toContain(
        `md-alert-${kind.toLowerCase()}"><p class="md-alert-title">${title}</p>`,
      );
  });

  it("with its words in a paragraph of their own, has no empty one", () => {
    expect(alerts("<blockquote>\n<p>[!WARNING]</p>\n<p>Careful.</p>\n</blockquote>")).toBe(
      '<blockquote class="md-alert md-alert-warning"><p class="md-alert-title">Warning</p>\n<p>Careful.</p>\n</blockquote>',
    );
  });

  it("is only a quote that starts so", () => {
    expect(html("> A plain quote [!NOTE] in it.")).toContain("<blockquote>");
    expect(html("> [!OTHER]\n> x")).toContain("<blockquote>");
    expect(html("[!NOTE] not quoted")).not.toContain("md-alert");
  });
});

describe("strikethrough", () => {
  it("is only between double tildes", () => {
    expect(html("~~gone~~ and ~~two words~~")).toContain("<del>gone</del> and <del>two words</del>");
    expect(html("It is ~2x faster (~30% less memory).")).toContain("<p>It is ~2x faster (~30% less memory).</p>");
    expect(html("H~2~O")).toContain("<p>H~2~O</p>");
    expect(html("~5 s and ~10 s, in ~/notes")).toContain("<p>~5 s and ~10 s, in ~/notes</p>");
    expect(html("~~ not one ~~")).not.toContain("<del>");
  });
});

describe("a diagram drawn in text", () => {
  const BOXES = "Sidebar ──▶ platform\n           │\n           └──▶ agent layer";

  it("is a block whose lines are drawn with boxes or arrows -- ASCII ones only in a block naming no language", () => {
    expect(isTextDiagram(BOXES)).toBe(true);
    expect(isTextDiagram("a → b\nb → c", "text")).toBe(true);
    expect(isTextDiagram("A --> B\nB --> C\nC --> D")).toBe(true);
    expect(isTextDiagram("A --> B\nB --> C\nC --> D", "js")).toBe(false);
    expect(isTextDiagram("def f(x):\n    return x")).toBe(false);
    expect(isTextDiagram("one → line only")).toBe(false);
  });

  it("is marked so in a message, and not wrapped as other code is", () => {
    expect(html("```\n" + BOXES + "\n```")).toContain('class="code-box code-diagram"');
    expect(html("```python\nx = 1\n```")).toContain('class="code-box"');
  });
});

describe("a Mermaid diagram", () => {
  const FLOW = "graph TD\n  A --> B";

  it("is marked to be drawn once its block is closed; one still streaming in is only its text", () => {
    expect(mermaidFence(FLOW, "```mermaid\n" + FLOW + "\n```\n")).toContain(
      `data-mermaid="${encodeURIComponent(FLOW)}"`,
    );
    expect(mermaidFence(FLOW, "```mermaid\n" + FLOW)).not.toContain("md-mermaid");
    // (through DOMPurify too: the source kept, "-->" and all)
    expect(html("```mermaid\n" + FLOW + "\n```")).toContain(
      `class="md-mermaid" data-mermaid="${encodeURIComponent(FLOW)}"`,
    );
    expect(html("```mermaid\n" + FLOW)).not.toContain("md-mermaid");
  });

  /** `text` drawn in the page, its diagrams drawn by a stand-in Mermaid once it answers. */
  async function drawn(text: string, render: (id: string, src: string) => Promise<{ svg: string }>) {
    const initialize = vi.fn();
    setMermaidLoader(async () => ({ initialize, render }));
    const box = document.createElement("div");
    box.innerHTML = html(text);
    document.body.append(box);
    drawDiagrams(box);
    await new Promise((r) => setTimeout(r, 0));
    return { box, initialize };
  }

  it("is drawn by Mermaid, strict, its source behind a button", async () => {
    const render = vi.fn(async () => ({ svg: '<svg id="x"><g><text>A</text></g></svg>' }));
    const { box, initialize } = await drawn("```mermaid\n" + FLOW + "\n```", render);
    expect(initialize).toHaveBeenCalledWith(expect.objectContaining({ securityLevel: "strict", startOnLoad: false }));
    expect(render).toHaveBeenCalledWith(expect.stringMatching(/^md-mermaid-\d+$/), FLOW);
    const el = box.querySelector(".md-mermaid")!;
    expect(el.classList.contains("is-drawn")).toBe(true);
    expect(el.querySelector(".md-mermaid-drawn svg text")?.textContent).toBe("A");
    const flip = el.querySelector<HTMLButtonElement>(".md-mermaid-flip")!;
    expect(flip.textContent).toBe("Source");
    flip.click();
    expect(el.classList.contains("show-source")).toBe(true);
    expect(flip.textContent).toBe("Diagram");
  });

  it("is drawn again in the theme's colours when the theme changes", async () => {
    const render = vi.fn(async (_id: string, src: string) => ({ svg: `<svg><text>${src.length}</text></svg>` }));
    const { box, initialize } = await drawn("```mermaid\ngraph TD\n  T\n```", render);
    const themes = () => initialize.mock.calls.map((c) => (c[0] as { theme: string }).theme);
    expect(themes()).toEqual(["dark"]);
    document.documentElement.dataset.theme = "light";
    await new Promise((r) => setTimeout(r, 0));
    await new Promise((r) => setTimeout(r, 0));
    expect(themes()).toEqual(["dark", "default"]);
    expect(render).toHaveBeenCalledTimes(2);
    expect(box.querySelectorAll(".md-mermaid-drawn")).toHaveLength(1);
    delete document.documentElement.dataset.theme;
    await new Promise((r) => setTimeout(r, 0));
  });

  it("drawn with a script in it: the script is taken out", async () => {
    const render = async () => ({
      svg: '<svg><script>alert(1)</script><g onclick="alert(2)"><text>B</text></g></svg>',
    });
    const { box } = await drawn("```mermaid\ngraph LR\n  B\n```", render);
    const pic = box.querySelector(".md-mermaid-drawn")!;
    expect(pic.innerHTML).not.toContain("script");
    expect(pic.innerHTML).not.toContain("onclick");
    expect(pic.querySelector("text")?.textContent).toBe("B");
  });

  it("Mermaid can't read: its text stays, why on hover", async () => {
    const render = async () => {
      throw new Error("Parse error on line 2:\n...");
    };
    const { box } = await drawn("```mermaid\ngraph TD\n  A -->\n```", render);
    const el = box.querySelector<HTMLElement>(".md-mermaid")!;
    expect(el.classList.contains("is-unread")).toBe(true);
    expect(el.title).toBe("Mermaid couldn't draw this: Parse error on line 2:");
    expect(el.querySelector(".md-mermaid-drawn")).toBeNull();
    expect(el.querySelector("pre")?.textContent).toContain("A -->");
  });

  it("each source is drawn once, however often its message is", async () => {
    const render = vi.fn(async () => ({ svg: "<svg><text>C</text></svg>" }));
    const { box } = await drawn("```mermaid\ngraph TD\n  C\n```", render);
    // the same message drawn again (as a message's box is, when its text changes): the same SVG, not drawn again
    const again = document.createElement("div");
    again.innerHTML = html("```mermaid\ngraph TD\n  C\n```");
    document.body.append(again);
    drawDiagrams(again);
    await new Promise((r) => setTimeout(r, 0));
    expect(render).toHaveBeenCalledTimes(1);
    expect(again.querySelector(".md-mermaid-drawn text")?.textContent).toBe("C");
    expect(box.querySelector(".md-mermaid-drawn text")?.textContent).toBe("C");
  });
});
