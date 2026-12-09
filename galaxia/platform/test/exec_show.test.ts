// galaxia.show (DESIGN.md, "Step 33", 33.5): an image a program shows itself, an image part of its answer after what
// it printed -- read through its executor where it is a path, so only where its executor may read -- and the limits
// the platform holds on them (exec.ts's Shown). Each test needs a sandbox, as exec.test.ts's do: skipped, saying why,
// where this machine can make none.
import assert from "node:assert/strict";
import { after, describe, it } from "node:test";
import { Programs, type Caller, type ProgramTool } from "../src/agents/exec.ts";
import { Sandboxes } from "../src/agents/sandbox.ts";
import type { ToolResult } from "../src/interfaces/apps.ts";
import { text } from "./agent_tools_parts.ts";
import { startSupervisor } from "./supervisor.ts";

const sup = await startSupervisor("gx-show-");
after(() => sup.stop());
const jobs = sup.jobs;
const made = await new Sandboxes({ jobs }).made();
const skip = "why" in made ? `not run: no sandbox here: ${made.why}` : false; // (selection/runners.py's NOT_RUN)

const tool = (name: string, kind: ProgramTool["kind"], more: Partial<ProgramTool> = {}): ProgramTool => ({
  name,
  description: `${name}'s description.`,
  inputSchema: { type: "object", properties: {} },
  kind,
  ...more,
});
const said = (t: string, isError = false): ToolResult => ({ content: [{ type: "text", text: t }], isError });
const TOOLS: ProgramTool[] = [];

describe("exec.ts: galaxia.show, an image in the answer", () => {
  // a 1x1 PNG: a real image, as small as one is
  const PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==";
  const READ = tool("executor_read", "machine", {
    tool: "read",
    inputSchema: {
      type: "object",
      required: ["path"],
      properties: { path: { type: "string" }, offset: { type: "integer" }, length: { type: "integer" } },
    },
  });
  /** The executor's `read` (apps/executor/executor/files.py): ok.png whole, big.png cut, notes.txt text, any other
   * path refused as outside its folders, in its words (places.py). */
  const reading: Caller = async (name, args) => {
    if (name !== "executor_read") return said("Shown.");
    const file = (more: Record<string, unknown>) => said(JSON.stringify({ path: args.path, ...more }));
    if (args.path === "ok.png") return file({ content: PNG, encoding: "base64" });
    if (args.path === "big.png") return file({ content: PNG, encoding: "base64", cut: 10 });
    if (args.path === "notes.txt") return file({ content: "hello", encoding: "utf-8" });
    return said(`read: ${String(args.path)}: outside this executor's folders`, true);
  };
  const show = (code: string, programs = new Programs({ jobs })) =>
    programs.run("c1", { code }, [...TOOLS, READ], reading);
  type Part = { type?: string; data?: string; mimeType?: string };
  const images = (r: ToolResult) => (r.content as Part[]).filter((x) => x.type === "image");

  it("puts an image shown, by its path or its bytes, in the answer after what was printed", { skip }, async () => {
    const got = await show(
      ["import base64", "galaxia.show('ok.png')", `galaxia.show(base64.b64decode('${PNG}'))`, "print('shown')"].join(
        "\n",
      ),
    );
    assert.equal(got.isError, false);
    assert.equal(text(got), "shown\n");
    assert.deepEqual(
      images(got).map((x) => [x.mimeType, x.data]),
      [
        ["image/png", PNG],
        ["image/png", PNG],
      ],
    );
  });

  it(
    "refuses a path the executor may not read, a read that came back cut, and what is no image",
    { skip },
    async () => {
      const got = await show(
        [
          "for f in (lambda: galaxia.show('/Users/someone/.ssh/id_rsa.png'), lambda: galaxia.show('big.png'),",
          "          lambda: galaxia.show('notes.txt'), lambda: galaxia.show(b'not an image'), lambda: galaxia.show(3)):",
          "    try:",
          "        f()",
          "    except Exception as e:",
          "        print(type(e).__name__, e)",
        ].join("\n"),
      );
      assert.deepEqual(text(got).trim().split("\n"), [
        "ToolError read: /Users/someone/.ssh/id_rsa.png: outside this executor's folders",
        "ValueError galaxia.show: big.png is larger than one read shows (10 bytes past it)",
        "ValueError galaxia.show: not a PNG, JPEG, GIF or WebP image",
        "ValueError galaxia.show: not a PNG, JPEG, GIF or WebP image",
        "TypeError galaxia.show: a path, bytes or a galaxia.Image, not int",
      ]);
      assert.equal(images(got).length, 0);
    },
  );

  it("holds its limits outside the program: how many, how big, of what type", { skip }, async () => {
    const got = await show(
      [
        "import base64",
        `png = base64.b64decode('${PNG}')`,
        "for _ in range(3):",
        "    galaxia.show(png)",
        "galaxia.show(png + b'0' * 200)",
        "# past the library's own check: the platform's holds",
        "galaxia._send({'show': {'mime': 'text/html', 'data': base64.b64encode(png).decode()}})",
        "galaxia._send({'show': {'mime': 'image/png', 'data': ''}})",
      ].join("\n"),
      new Programs({ jobs, limits: { images: 2, image: 200 } }),
    );
    assert.equal(images(got).length, 2);
    assert.deepEqual(text(got).trim().split("\n"), [
      "(galaxia.show: an image not shown: a program shows 2 images at most)",
      "(galaxia.show: an image not shown: 270 bytes, past the 200 bytes an image may be)",
      "(galaxia.show: an image not shown: not one of image/png, image/jpeg, image/gif, image/webp)",
      "(galaxia.show: an image not shown: no bytes)",
    ]);
  });
});
