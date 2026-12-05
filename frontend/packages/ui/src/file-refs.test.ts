// Pictures and paths a message names, drawn from the agent's machine (file-refs.ts): a picture of a file never asked
// of the page's own origin, its bytes read for the agent and drawn inside a link to its file (one not read: the link,
// its words, why on hover); a span of inline code that is only a path made a link where the agent's machine has that
// file or folder -- asked once for a box, kept after.
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import {
  drawFiles,
  forget,
  pathInCode,
  pathOfSource,
  setAgentFiles,
  type AgentFiles,
  type AgentRef,
} from "./file-refs";
import { markdown, markdownHtml, replyBlocksFrom } from "./md";
import { HARNESS_INFO, loadVendored } from "./testing";

const AGENT: AgentRef = { group: "g", channel: "a1" };
const PNG = new Uint8Array([0x89, 0x50, 0x4e, 0x47]);

beforeAll(() => {
  loadVendored();
  replyBlocksFrom(() => HARNESS_INFO);
  // (jsdom has no Blob URLs)
  URL.createObjectURL = vi.fn(() => "blob:picture");
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => {
  setAgentFiles(null);
  document.body.replaceChildren();
});

/** A reader for AGENT whose machine has `there` (path -> kind) and these pictures, each ask kept. */
function reader(there: Record<string, string> = {}, pictures: Record<string, Uint8Array | string> = {}) {
  const asked = { paths: [] as string[][], images: [] as string[] };
  const r: AgentFiles = {
    agentOf: () => AGENT,
    paths: async (_a, paths) => {
      asked.paths.push(paths);
      return paths.map((p) => ({ path: p.replace(/^~\//, "/home/me/"), type: there[p] ?? null }));
    },
    image: async (_a, path) => {
      asked.images.push(path);
      const got = pictures[path];
      if (got === undefined) throw new Error("no such file");
      if (typeof got === "string") throw new Error(got);
      return { type: "image/png", data: got, path: path.replace(/^~\//, "/home/me/") };
    },
  };
  setAgentFiles(r);
  return asked;
}

/** `text` drawn as a message is, in the page; its files drawn once what was asked has answered. */
async function drawn(text: string): Promise<HTMLElement> {
  const box = document.createElement("div");
  box.className = "md";
  box.innerHTML = markdownHtml(text) ?? "";
  document.body.append(box);
  drawFiles(box);
  await new Promise((r) => setTimeout(r, 0));
  return box;
}

describe("a picture of a file", () => {
  it("keeps its path and is never asked of the page's own origin", () => {
    const html = markdownHtml("![before and after](/private/tmp/s/bar/before-after.png)") ?? "";
    expect(html).toContain('data-file="/private/tmp/s/bar/before-after.png"');
    expect(html).not.toContain("src=");
    // a web picture is left as it is
    expect(markdownHtml("![x](https://example.com/x.png)")).toContain('src="https://example.com/x.png"');
    expect(markdownHtml("![x](~/shots/x.png)")).toContain('data-file="~/shots/x.png"');
  });

  it("is drawn from the bytes read on the agent's machine, inside a link to its file", async () => {
    const asked = reader({}, { "/private/tmp/s/shot.png": PNG });
    const box = await drawn("Here:\n\n![before and after](/private/tmp/s/shot.png)");
    const a = box.querySelector("a.md-picture")!;
    expect(a.getAttribute("href")).toBe("/private/tmp/s/shot.png");
    expect(a.hasAttribute("data-path")).toBe(true);
    expect(a.querySelector("img")!.getAttribute("src")).toBe("blob:picture");
    expect(asked.images).toEqual(["/private/tmp/s/shot.png"]);
  });

  it("not read: a link to its file, its words, and why on hover", async () => {
    reader({}, { "/x/huge.png": "too big to show (9.0 MB; 8 MB at most)" });
    const box = await drawn("![a screenshot](/x/huge.png)");
    const a = box.querySelector("a.md-picture")!;
    expect(a.classList.contains("md-picture-unread")).toBe(true);
    expect(a.textContent).toBe("a screenshot");
    expect(a.getAttribute("title")).toBe("/x/huge.png: too big to show (9.0 MB; 8 MB at most)");
    expect(a.querySelector("img")).toBeNull();
  });

  it("with nothing to read it (another panel): the link to its file at once", async () => {
    const box = await drawn("![](file:///x/my%20shot.png)");
    const a = box.querySelector("a.md-picture")!;
    expect(a.getAttribute("href")).toBe("/x/my shot.png");
    expect(a.textContent).toBe("/x/my shot.png");
  });

  it("from its user's home: a link to the path its machine names, once read", async () => {
    reader({}, { "~/shots/a.png": PNG });
    const box = await drawn("![a](~/shots/a.png)");
    const a = box.querySelector("a.md-picture")!;
    expect(a.getAttribute("href")).toBe("/home/me/shots/a.png");
    expect(a.querySelector("img")!.getAttribute("src")).toBe("blob:picture");
  });

  it("from its user's home, not read: its words, and no link the page can't open", async () => {
    reader({}, {});
    const box = await drawn("![a](~/shots/gone.png)");
    expect(box.querySelector("a")).toBeNull();
    expect(box.querySelector("span.md-picture-unread")!.textContent).toBe("a");
  });

  it("is read once, however often its message is drawn", async () => {
    const asked = reader({}, { "/x/a.png": PNG });
    await drawn("![a](/x/a.png)");
    await drawn("![a](/x/a.png)");
    expect(asked.images).toEqual(["/x/a.png"]);
  });

  it("in a box made before it is in the page (markdown()): drawn once it is", async () => {
    reader({}, { "/x/a.png": PNG });
    const box = markdown("![a](/x/a.png)");
    document.body.append(box);
    await new Promise((r) => requestAnimationFrame(() => setTimeout(r, 0)));
    expect(box.querySelector("a.md-picture img")!.getAttribute("src")).toBe("blob:picture");
  });
});

describe("a path in inline code", () => {
  it("is only a span that is an absolute path, perhaps with a line", () => {
    expect(pathInCode("/Users/me/app/x.py")).toEqual({ path: "/Users/me/app/x.py", line: 0 });
    expect(pathInCode("~/notes.md:12")).toEqual({ path: "~/notes.md", line: 12 });
    expect(pathInCode("/a/b.ts:3:7")).toEqual({ path: "/a/b.ts", line: 3 });
    expect(pathInCode("/a/b.ts#L40")).toEqual({ path: "/a/b.ts", line: 40 });
    expect(pathInCode("/Users/me/app/src/")).toEqual({ path: "/Users/me/app/src/", line: 0 });
    for (const not of [
      "main",
      "src/x.py",
      "/",
      "~/",
      "//host/x",
      "/a b",
      "ls /tmp",
      "/api/x?y=1",
      "$HOME/x",
      "/a/*.py",
    ])
      expect(pathInCode(not)).toBeNull();
  });

  it("is a link where the agent's machine has it, asked once for the box; else as written", async () => {
    const asked = reader({ "/Users/me/app/x.py": "file", "~/proj": "folder" });
    const box = await drawn(
      "See `/Users/me/app/x.py:12`, `~/proj`, the route `/apps/connect`, `ls /tmp` and\n\n```\n/Users/me/app/x.py\n```",
    );
    const links = [...box.querySelectorAll("a.md-path")];
    expect(links.map((a) => [a.getAttribute("href"), a.textContent])).toEqual([
      ["/Users/me/app/x.py#L12", "/Users/me/app/x.py:12"],
      ["/home/me/proj", "~/proj"],
    ]);
    expect(links.every((a) => a.hasAttribute("data-path") && a.firstElementChild?.tagName === "CODE")).toBe(true);
    expect(links[1].getAttribute("title")).toBe("/home/me/proj (a folder)");
    expect(asked.paths).toEqual([["/Users/me/app/x.py", "~/proj", "/apps/connect"]]);
    expect(box.querySelector("pre a")).toBeNull();
  });

  it("found is kept; not found is asked again after a while", async () => {
    const asked = reader({ "/a/x.py": "file" });
    await drawn("`/a/x.py` `/a/gone.py`");
    await drawn("`/a/x.py` `/a/gone.py`");
    expect(asked.paths).toEqual([["/a/x.py", "/a/gone.py"]]);
    const later = Date.now() + 31_000;
    vi.spyOn(Date, "now").mockReturnValue(later);
    await drawn("`/a/x.py` `/a/gone.py`");
    vi.restoreAllMocks();
    expect(asked.paths).toEqual([["/a/x.py", "/a/gone.py"], ["/a/gone.py"]]);
  });

  it("is left as written where nothing reads the agent's files", async () => {
    const box = await drawn("`/Users/me/app/x.py`");
    expect(box.querySelector("a")).toBeNull();
  });
});

describe("a path written in a picture's source", () => {
  it("is its file:// URL's path, %-escapes undone", () => {
    expect(pathOfSource("file:///x/a%20b.png")).toBe("/x/a b.png");
    expect(pathOfSource("file://localhost/x/a.png")).toBe("/x/a.png");
    expect(pathOfSource("shots/a.png")).toBe("shots/a.png");
    expect(pathOfSource("/x/100%.png")).toBe("/x/100%.png");
  });
});

afterEach(() => forget());
