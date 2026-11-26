// An app's process, as the dashboard starts one: marked GALAXIA_APP, its stdin and stdout the protocol's -- what it
// prints, and what a child it starts prints, in its log (stderr), never on the protocol; its children not marked; its
// clock held behind; ended with status 0 once its stdin closes. And the generated calls are the definition's.
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { describe, it } from "node:test";
import { FakeDashboard, manifestOf } from "./testing.ts";

const INDEX = path.join(import.meta.dirname, "index.ts");
const APP = `
console.log("printed before the SDK");
import { execFileSync } from "node:child_process";
import { connect, ToolResult } from ${JSON.stringify(INDEX)};
console.log("printed after it");
execFileSync(process.execPath, ["-e", "console.log('a child: ' + (process.env.GALAXIA_APP || 'not marked'))"], { stdio: "inherit" });
const galaxia = await connect();
if ((await connect()) !== galaxia) throw new Error("connect() again: another object");
galaxia.tools.handle("now", () => ToolResult.json({ now: Date.now() }));
await galaxia.run();
console.error("cleaned up");
`;

describe("an app's process", () => {
  it("speaks the protocol on its stdin and stdout, prints to its log, and ends with its input", async () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "galaxia-node-app-"));
    fs.writeFileSync(path.join(dir, "app.ts"), APP);
    const proc = spawn(process.execPath, ["--experimental-strip-types", "--no-warnings", "app.ts"], {
      cwd: dir,
      env: { ...process.env, GALAXIA_APP: "probe", GALAXIA_CLOCK_BEHIND: "3600" },
      stdio: ["pipe", "pipe", "pipe"],
    });
    let log = "";
    proc.stderr.on("data", (c: Buffer) => (log += c));
    const ended = new Promise<number | null>((resolve) => proc.on("exit", resolve));
    const dash = new FakeDashboard("probe", manifestOf({ name: "probe", tools: [{ name: "now" }] }));
    const theirs = await dash.connect(proc.stdout, proc.stdin);
    assert.equal(theirs.app, "probe");
    assert.match(String(theirs.library), /^@galaxia\/app /);
    const inst = await dash.open();
    const got = (await dash.ask("tool", { instance: { ...inst }, tool: "now", args: {}, caller: {} })) as {
      content: { text: string }[];
    };
    const now = JSON.parse(got.content[0].text).now as number;
    assert.ok(Math.abs(Date.now() - 3600_000 - now) < 60_000, `its clock held an hour behind: ${now}`);
    dash.close();
    assert.equal(await ended, 0, log);
    assert.match(log, /printed before the SDK\n/); // (an import is hoisted: the SDK takes the pipes first)
    assert.match(log, /printed after it\n/);
    assert.match(log, /a child: not marked\n/);
    assert.match(log, /cleaned up\n/);
  });

  it("not started by the dashboard: connect() refuses", () => {
    const out = execFileSync(
      process.execPath,
      [
        "--experimental-strip-types",
        "--no-warnings",
        "--input-type=module",
        "-e",
        `import { connect } from ${JSON.stringify(INDEX)}; connect().catch((e) => console.log(e.kind));`,
      ],
      { env: { ...process.env, GALAXIA_APP: "" }, encoding: "utf8" },
    );
    assert.equal(out.trim(), "not_started");
  });
});

describe("the generated calls", () => {
  it("are what the interface's definition makes (pnpm gen:app)", () => {
    execFileSync(process.execPath, [path.join(import.meta.dirname, "../scripts/gen-app.mjs"), "--check"], {
      stdio: "pipe",
    });
  });
});
