// An app's backend as a supervisor's process (apps/backends/supervised.ts, step 23), against a real supervisor
// (galaxia/core/supervisor/supervisor.py, run here on a home of its own) and its client (connections/services/
// supervisor.ts): started behind its gate, its hello read over the supervisor's `stream`, calls answered; started again
// by the supervisor when it dies, and attached again; let go of by one platform and attached by the next -- reattached
// where its library takes it, else restarted.
import assert from "node:assert/strict";
import { spawn, type ChildProcess } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { after, before, describe, it } from "node:test";
import { Log } from "../src/apps/backends/process.ts";
import { SupervisedProcess } from "../src/apps/backends/supervised.ts";
import { Supervisor, type SupervisorAt } from "../src/connections/services/supervisor.ts";

const ROOT = path.resolve(import.meta.dirname, "../../..");
const TMP = fs.realpathSync(process.env.TMPDIR || os.tmpdir());

/** A backend speaking the protocol by hand: "echo" answers its args with its pid, "die" ends it; a reattach
 * (`FAKE_REATTACH`) said in its hello and answered with its hello again. */
const FAKE = `
import readline from "node:readline";
const rl = readline.createInterface({ input: process.stdin });
const send = (m) => process.stdout.write(JSON.stringify(m) + "\\n");
const hello = { hello: { protocol: "1.6", app: "fake", library: "fake 1", ...(process.env.FAKE_REATTACH ? { reattach: true } : {}) } };
send(hello);
const text = (t) => ({ content: [{ type: "text", text: t }], isError: false });
let galaxia = 0;
rl.on("line", (line) => {
  const m = JSON.parse(line);
  if (m.hello) { galaxia += 1; if (galaxia > 1 && m.hello.reattach) send(hello); return; }
  if (m.call === "tool") {
    if (m.args.tool === "die") process.exit(3);
    return send({ reply: m.id, value: text(process.pid + " " + JSON.stringify(m.args.args) + " " + galaxia) });
  }
  if (m.call) send({ reply: m.id, value: null });
});
`;

let home = "";
let sup: ChildProcess | null = null;
let at: SupervisorAt = { socket: "", token: "" };

before(async () => {
  home = fs.mkdtempSync(path.join(TMP, "gx-supervised-"));
  fs.writeFileSync(path.join(home, "fake.mjs"), FAKE);
  const script = path.join(ROOT, "galaxia/core/supervisor/supervisor.py");
  sup = spawn(process.env.GALAXIA_TEST_PYTHON || "python3", ["-I", "-S", script, "--home", home, "--watch-stdin"], {
    stdio: ["pipe", "ignore", "inherit"],
  });
  const pidFile = path.join(home, "run", "supervisor.pid");
  for (let i = 0; i < 200 && !fs.existsSync(pidFile); i++) await new Promise((ok) => setTimeout(ok, 50));
  const said = JSON.parse(fs.readFileSync(pidFile, "utf8")) as { socket: string };
  at = { socket: said.socket, token: fs.readFileSync(path.join(home, "run", "supervisor.token"), "utf8").trim() };
});
after(() => {
  sup?.stdin?.end(); // (--watch-stdin: it ends, and everything it ran)
  fs.rmSync(home, { recursive: true, force: true });
});

function backend(client: Supervisor, env: NodeJS.ProcessEnv = {}): SupervisedProcess {
  return new SupervisedProcess({
    name: "fake",
    folder: home,
    command: [process.execPath, path.join(home, "fake.mjs")],
    serve: async () => null,
    calls: [],
    log: new Log(path.join(home, "apps", "fake", "log"), Infinity),
    env: { PATH: process.env.PATH, ...env },
    supervisor: client,
  });
}

async function echo(p: SupervisedProcess, args: Record<string, unknown> = {}): Promise<string[]> {
  const got = (await p.request("tool", { tool: "echo", args }, 10)) as { value: { content: { text: string }[] } };
  return got.value.content[0].text.split(" ");
}

describe("an app's backend as a supervisor's process", () => {
  it("is started behind its gate, said hello to over its stream, and answers", { timeout: 60_000 }, async () => {
    const client = new Supervisor(at);
    const p = backend(client);
    const [pid, args] = await echo(p, { a: 1 });
    assert.equal(args, '{"a":1}');
    const listed = (await client.list()).find((x) => x.name === "app-fake");
    assert.equal(listed?.pid, Number(pid));
    assert.equal(listed?.output, "stream");
    assert.equal(listed?.labels.said_hello, Number(pid)); // (what the next platform reads)
    await p.stop();
    assert.equal((await client.list()).find((x) => x.name === "app-fake")?.state ?? "exited", "exited");
    await client.collect("app-fake").catch(() => null);
    client.close();
  });

  it("is started again by the supervisor when it dies, and attached again", { timeout: 60_000 }, async () => {
    const client = new Supervisor(at);
    const p = backend(client);
    const [before] = await echo(p);
    await p.request("tool", { tool: "die", args: {} }, 5).catch(() => null);
    let after = before;
    for (let i = 0; i < 100 && after === before; i++)
      after = await echo(p).then(
        ([x]) => x,
        () => before,
      );
    assert.notEqual(after, before);
    await p.stop();
    await client.collect("app-fake").catch(() => null);
    client.close();
  });

  it(
    "is let go of by one platform, and restarted by the next where its library takes no reattach",
    { timeout: 60_000 },
    async () => {
      const first = new Supervisor(at);
      const was = backend(first);
      const [before] = await echo(was);
      await was.detach();
      first.close();
      assert.equal((await new Supervisor(at).list()).find((x) => x.name === "app-fake")?.pid, Number(before)); // runs on
      const next = new Supervisor(at);
      const now = backend(next);
      const [after] = await echo(now);
      assert.notEqual(after, before); // (restarted: it said its hello to the platform before)
      await now.stop();
      await next.collect("app-fake").catch(() => null);
      next.close();
    },
  );

  it(
    "is reattached by the next platform where its library takes it: the same process, its hello again",
    { timeout: 60_000 },
    async () => {
      const first = new Supervisor(at);
      const was = backend(first, { FAKE_REATTACH: "1" });
      const [before, , hellos] = await echo(was);
      assert.equal(hellos, "1");
      await was.detach();
      first.close();
      const next = new Supervisor(at);
      const now = backend(next, { FAKE_REATTACH: "1" });
      const [after, , again] = await echo(now);
      assert.equal(after, before); // (the same process: its state kept)
      assert.equal(again, "2"); // (Galaxia's hello again, with `reattach`)
      assert.equal((await next.list()).find((x) => x.name === "app-fake")?.labels.reattach, true);
      await now.stop();
      await next.collect("app-fake").catch(() => null);
      next.close();
    },
  );
});
