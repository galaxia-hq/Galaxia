import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { mk } from "./list_view.ts";
import { platform, type Row } from "./relationships_home.ts";

describe("coordinator scopes", () => {
  it("starts only one coordinator for concurrent requests naming the group and its folder", async () => {
    const rows: Row[] = [];
    const { places, agents } = platform({
      rows,
      answer: (op, args) => {
        if (op === "start") {
          const row = { session_id: "crew", gatherer: (args.spec as Row).group, role: "coordinator" };
          rows.push(row);
          return { agent: row.session_id };
        }
        if (op === "session") return rows.find((r) => r.session_id === args.agent);
        return undefined;
      },
    });
    const node = `folder:${mk({ places }, "Work")}`;
    places.kept.setGroup(node, "g");

    const [folder, legacy] = await Promise.all([places.startCoordinator(node), places.startCoordinator("group:g")]);
    assert.equal(folder.session_id, "crew");
    assert.deepEqual(legacy, folder);
    assert.deepEqual(places.over.overs(), { crew: node });
    assert.equal(agents.asked.filter(([op]) => op === "start").length, 1);
  });

  it("migrates a sole legacy scope once and preserves a duplicate until its role is explicitly changed", async () => {
    const rows = [
      { session_id: "older", gatherer: "g", role: "coordinator", created_at: "2020-01-01" },
      { session_id: "newer", gatherer: "g", role: "coordinator", created_at: "2020-02-01" },
      { session_id: "other", gatherer: "h", role: "coordinator", created_at: "2020-03-01" },
    ];
    const old = { all: false, agents: [], groups: ["g"], label: "g" };
    const { places, agents } = platform({ rows, answer: (op) => (op === "scopes" ? { older: old } : undefined) });
    const g = `folder:${mk({ places }, "Work")}`;
    const h = `folder:${mk({ places }, "Other")}`;
    places.kept.setGroup(g, "g");
    places.kept.setGroup(h, "h");
    places.over.setOver(["newer"], g);

    const scopes = await places.coordinators.follow();
    assert.deepEqual(scopes.older, old);
    assert.deepEqual(places.over.overs(), { newer: g, other: h });
    assert.equal((await places.startCoordinator("g")).session_id, "newer");
    assert.equal((await places.startCoordinator(g)).session_id, "newer");
    const calls = agents.asked.filter(([op]) => ["start", "stop", "set_role", "set_scope"].includes(op));
    await places.coordinators.follow();
    assert.deepEqual(
      agents.asked.filter(([op]) => ["start", "stop", "set_role", "set_scope"].includes(op)),
      calls,
    );

    rows[0].role = "";
    assert.equal((await places.startCoordinator("group:g")).session_id, "newer");
    assert.deepEqual(places.over.overs(), { newer: g, other: h });
  });

  it("refuses an ambiguous group and preserves its unresolved legacy scope", async () => {
    const rows = [{ session_id: "older", gatherer: "g", role: "coordinator" }];
    const { places } = platform({ rows });
    for (const name of ["One", "Two"]) places.kept.setGroup(`folder:${mk({ places }, name)}`, "g");
    await assert.rejects(places.startCoordinator("g"), /no unique folder/);
    await places.coordinators.follow();
    assert.deepEqual(places.over.overs(), {});
  });
});
