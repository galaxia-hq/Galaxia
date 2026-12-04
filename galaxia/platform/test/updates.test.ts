// updates/ on fake jobs: update.plan runs `galaxia update --plan --json` and adds the home's open agents and the apps
// with a newer commit (labels and windows open from the catalog), kept a while unless the tests' plan is asked or an
// update runs; update.start runs `--start` with what was asked, refusing what is no commit or no app's name;
// update.progress reads <home>/run/update.json.
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { describe, it } from "node:test";
import type { CallContext } from "../src/interfaces/dispatch.ts";
import type { JobOptions, Jobs, Ran } from "../src/interfaces/services.ts";
import { PLAN_KEPT, Updates } from "../src/updates/updates.ts";

const PLAN = { can: true, why_not: null, up_to_date: false, target: { commit: "abcdef0123456789" }, restarts: [] };

function made(answer: (argv: readonly string[]) => Partial<Ran> = () => ({ stdout: JSON.stringify(PLAN) })) {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), "updates-"));
  const ran: { argv: readonly string[]; o: JobOptions }[] = [];
  const jobs: Jobs = {
    run: async (argv, o) => {
      ran.push({ argv, o });
      return { code: 0, stdout: "", stderr: "", timedOut: false, ...answer(argv) };
    },
    stream: () => Promise.reject(new Error("not here")),
  };
  let now = 1000;
  const u = new Updates({
    home,
    jobs,
    python: "/py",
    env: { PATH: "/bin", VIRTUAL_ENV: "/venv" },
    catalog: {
      updates: async () => ({ notes: "c0ffee", slack: "beef" }),
      catalog: async () => ({
        installed: [
          { name: "notes", label: "Notes", open: { making_ag: 2, other: 1 } },
          { name: "slack", label: "Slack", open: {} },
        ],
      }),
    },
    agents: {
      call: async (op) => {
        assert.equal(op, "agents");
        return [
          { agent: "a1", name: "one", group: "g", status: "running" },
          { agent: "a2", name: null, group: "g", status: "idle" },
          { agent: "a3", name: "gone", group: "g", status: "closed" },
        ];
      },
    },
    now: () => now,
  });
  return { u, home, ran, tick: (s: number) => (now += s), answers: u.answers() };
}

const C = {} as CallContext;

describe("updates", () => {
  it("plans with the command, the home's open agents and the apps with a newer commit", async () => {
    const t = made();
    const got = (await t.answers["update.plan"](C, {})) as Record<string, unknown>;
    assert.deepEqual(t.ran[0].argv, ["/py", "-P", "-m", "galaxia.cli.update", "--home", t.home, "--plan", "--json"]);
    assert.equal(t.ran[0].o.env?.VIRTUAL_ENV, undefined);
    assert.equal(got.can, true);
    assert.deepEqual(got.agents, [
      { agent: "a1", name: "one", group: "g", status: "running" },
      { agent: "a2", name: null, group: "g", status: "idle" },
    ]);
    assert.deepEqual(got.apps, [
      { name: "notes", label: "Notes", commit: "c0ffee", open: 3 },
      { name: "slack", label: "Slack", commit: "beef", open: 0 },
    ]);
  });

  it("keeps a plan a while, not the tests' plan, and not while an update runs", async () => {
    const t = made();
    await t.answers["update.plan"](C, {});
    await t.answers["update.plan"](C, {});
    assert.equal(t.ran.length, 1);
    await t.answers["update.plan"](C, { tests: true });
    assert.deepEqual(t.ran[1].argv.slice(-3), ["--plan", "--tests", "--json"]);
    fs.mkdirSync(path.join(t.home, "run"));
    fs.writeFileSync(path.join(t.home, "run", "update.json"), JSON.stringify({ state: "running" }));
    await t.answers["update.plan"](C, {});
    assert.equal(t.ran.length, 3);
    fs.writeFileSync(path.join(t.home, "run", "update.json"), JSON.stringify({ state: "done" }));
    t.tick(PLAN_KEPT + 1);
    await t.answers["update.plan"](C, {});
    assert.equal(t.ran.length, 4);
  });

  it("says what the command said where it answers no plan", async () => {
    const t = made(() => ({ code: 1, stdout: "", stderr: "Traceback\nImportError: no galaxia" }));
    await assert.rejects(() => Promise.resolve(t.answers["update.plan"](C, {})), /ImportError: no galaxia/);
  });

  it("starts the update asked, and refuses what is no commit or no app", async () => {
    const t = made(() => ({ stdout: JSON.stringify({ started: true, log: "/l" }) }));
    const got = await t.answers["update.start"](C, { to: "abcdef01", force: true, apps: ["notes", "slack"] });
    assert.deepEqual(got, { started: true, log: "/l" });
    assert.deepEqual(t.ran[0].argv.slice(6), [
      "--start",
      "--to",
      "abcdef01",
      "--force",
      "--apps",
      "notes,slack",
      "--json",
    ]);
    await assert.rejects(() => Promise.resolve(t.answers["update.start"](C, { to: "main; rm" })), /no commit/);
    await assert.rejects(
      () => Promise.resolve(t.answers["update.start"](C, { to: "abcdef01", apps: ["a b"] })),
      /no app/,
    );
    assert.equal(t.ran.length, 1);
  });

  it("reads the progress the command keeps, null where none ran", async () => {
    const t = made();
    assert.equal(t.answers["update.progress"](C, {}), null);
    fs.mkdirSync(path.join(t.home, "run"));
    fs.writeFileSync(path.join(t.home, "run", "update.json"), JSON.stringify({ state: "running", step: "build" }));
    assert.deepEqual(t.answers["update.progress"](C, {}), { state: "running", step: "build" });
  });
});
