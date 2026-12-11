import assert from "node:assert/strict";
import { it } from "node:test";
import { Programs } from "../src/agents/exec.ts";
import { AgentTools } from "../src/agents/tools.ts";
import { AgentRoutes } from "../src/connections/mcp/agent_routes.ts";
import { app, inst, OPEN_RUNS, parts, req, ROWS } from "./agent_tools_parts.ts";

it("lists only the program tools for a launch with skills, without hiding capabilities from programs", async () => {
  const { p } = parts({
    apps: [
      app("notes", { access: "group", instructions: "Read the notebook with notes_read." }),
      app("paper_news", {
        access: "group",
        label: "Manifest label marker",
        description: "Manifest description marker",
        instructions: "Read the feed. " + "!" + String.fromCharCode(96) + "command" + String.fromCharCode(96),
      }),
      app("files", { access: "group" }),
      app("book"),
    ],
    usable: { c1: [[inst("b1", "book"), "your task (task:1)"]] },
  });
  const programs = new Programs();
  programs.available = async () => true;
  const g = new AgentTools(p, programs);
  g.origin = "http://127.0.0.1:4999";
  const kit = await g.launchKit(ROWS[0]);
  const names = Object.keys(kit.skills ?? {});
  assert.deepEqual(names.sort(), [
    "galaxia-app-book",
    "galaxia-app-files",
    "galaxia-app-paper-news",
    "galaxia-cli",
    "galaxia-coordination",
    "galaxia-notes",
  ]);
  assert.match(kit.skills?.["galaxia-notes"] ?? "", /apps_help.*notes/);
  assert.doesNotMatch(kit.skills?.["galaxia-notes"] ?? "", /Read the notebook/);
  assert.match(kit.skills?.["galaxia-app-paper-news"] ?? "", /apps_help.*paper_news/);
  assert.doesNotMatch(kit.skills?.["galaxia-app-paper-news"] ?? "", /Read the feed|Manifest.*marker|command/);
  assert.equal(kit.instructions, "Use book.");
  assert.equal(kit.skill_instructions, "");
  const routes = new AgentRoutes({ tools: g, sessions: async () => ROWS, now: Date.now, runs: OPEN_RUNS });
  const init = req(
    "/mcp/c1",
    { jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-03-26" } },
    "c1",
  );
  const skillsQuery = { app_skills: names.map((name) => name.slice("galaxia-".length)).join(",") };
  const plain = await routes.mcp(init);
  const native = await routes.mcp({ ...init, query: skillsQuery });
  assert.match(plain.body.toString(), /Read the notebook with notes_read/);
  assert.match(native.body.toString(), /Use the galaxia-notes skill/);
  assert.match(native.body.toString(), /Use the galaxia-coordination skill/);
  assert.match(native.body.toString(), /apps_help.*galaxia.actors.send/);
  assert.doesNotMatch(native.body.toString(), /Read the notebook with notes_read/);
  const list = req("/mcp/c1", { jsonrpc: "2.0", id: 2, method: "tools/list" }, "c1");
  const tools = JSON.parse((await routes.mcp({ ...list, query: skillsQuery })).body.toString()).result.tools;
  assert.deepEqual(
    tools.map((tool: { name: string }) => tool.name),
    ["galaxia_exec", "galaxia_running", "galaxia_output", "galaxia_kill"],
  );
  assert.match(tools[0].description, /apps_help.*galaxia.actors.send/);
  assert.ok((await g.tools("g")).some((tool) => tool.name === "notes_add"));
  const available = (await g.programTools(ROWS[0])).map((tool) => tool.name);
  assert.ok(available.includes("notes_add") && available.includes("actors_send"));
  programs.available = async () => false;
  const fallback = await g.launchKit(ROWS[0]);
  assert.equal(fallback.skills, undefined);
  assert.equal(fallback.instructions, "Use book.");
});
