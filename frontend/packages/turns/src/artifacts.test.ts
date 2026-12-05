// What an agent made for the user to look at, as Chat's view keeps it (artifacts.ts): each turn's once by its key, the
// first action kept; a card among the turn's replies for a kind its reply doesn't show already (a page yes, an html page
// drawn live no); the session's folded across its turns, the latest said first -- from a pass over events as the agent
// layer reads them (heads.ts).
import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { ARTIFACT, folded, keep, sessionArtifacts, type Artifact } from "./artifacts.ts";
import { pass, type Ev } from "./heads.ts";
import type { Obj, Part } from "./types.ts";

const URL = "https://claude.ai/artifact/PY6pvhQbA3y95JFVp1rkod";
const page = (action: string, version: string | null, title = "File map") => ({
  kind: "page",
  key: "b680b2ae",
  title,
  action,
  version,
  show: { url: URL },
});
const chart = {
  kind: "html",
  key: "html:ada0eb2f",
  title: "Commits per day",
  action: "made",
  version: null,
  show: { index: 0 },
};

describe("an artifact said again", () => {
  it("keeps its first action and takes the latest version, title and link", () => {
    const made = folded(undefined, page("made", "v1"), 1, 10);
    const changed = folded(made, page("changed", "v2", ""), 2, 20);
    assert.deepEqual(
      [changed.action, changed.version, changed.title, changed.at, changed.row],
      ["made", "v2", "File map", 2, 20],
    );
    const gone = folded(changed, { ...page("deleted", null, ""), show: { url: null } }, 3, 30);
    assert.equal(gone.action, "deleted");
    assert.deepEqual(gone.show, { url: URL }); // (its link kept from before: a delete may name none)
    assert.equal(folded(gone, page("changed", "v4"), 4, 40).action, "changed");
  });
});

describe("a turn's artifacts", () => {
  it("once by key; a card only for a kind its reply doesn't show, updated where it was first said", () => {
    const head: Obj = { replies: [] };
    keep(head, [page("made", "v1")], 3, 1, 10);
    keep(head, [chart], 4, 2, 11);
    keep(head, [page("changed", "v2")], 7, 3, 12);
    assert.deepEqual(
      (head.artifacts as Artifact[]).map((a) => [a.kind, a.action, a.version]),
      [
        ["page", "made", "v2"],
        ["html", "made", null],
      ],
    );
    const cards = (head.replies as Obj[]).filter((r) => r.kind === ARTIFACT);
    assert.equal(cards.length, 1);
    assert.equal(cards[0]._o, 3);
    assert.equal((cards[0].artifact as Artifact).version, "v2");
  });
});

describe("the session's artifacts", () => {
  it("folded across its turns, the latest said first, each with its turn", () => {
    const turns = [
      { n: 0, artifacts: [folded(undefined, page("made", "v1"), 1, 10)] },
      { n: 1, artifacts: [folded(undefined, chart, 2, 20)] },
      { n: 2, artifacts: [folded(undefined, page("changed", "v2"), 3, 30)] },
    ];
    const got = sessionArtifacts(turns);
    assert.deepEqual(
      got.map((a) => [a.key, a.action, a.version, a.n]),
      [
        ["b680b2ae", "made", "v2", 2],
        ["html:ada0eb2f", "made", null, 1],
      ],
    );
  });
});

describe("a pass over the agent layer's events", () => {
  const ev = (row: number, type: string, parts: Part[], stored: [string, string] | null = null): Ev => ({
    row,
    type,
    at: row,
    parts,
    stored,
  });
  it("puts each turn's artifacts on its head, and a page's card among its replies", () => {
    const evs = [
      ev(
        1,
        "user_message",
        [{ kind: "text", role: "user", text: "Publish the map" } as Part],
        ["user", "Publish the map"],
      ),
      ev(2, "tool_call", [{ kind: "call", id: "t1", name: "mcp__claude-artifacts__publish_files", input: {} } as Part]),
      ev(3, "tool_output", [{ kind: "result", id: "t1", text: "{}", artifacts: [page("made", "v1")] } as Part]),
      ev(4, "agent_message", [
        {
          kind: "text",
          role: "assistant",
          text: "Published. And a chart:\n\n```html\n<svg/>\n```",
          artifacts: [chart],
        } as Part,
      ]),
    ];
    const { turns } = pass({ stops: [], held: [], reports: {}, sent: [] }, evs, null, true);
    assert.equal(turns.length, 1);
    const t = turns[0];
    assert.deepEqual(
      (t.artifacts as Artifact[]).map((a) => [a.kind, a.row]),
      [
        ["page", 3],
        ["html", 4],
      ],
    );
    // its card after the turn's messages, under the last (never folded away with the earlier); `after` its own
    assert.deepEqual(
      t.replies.map((r) => r.kind),
      ["text", ARTIFACT],
    );
    assert.equal(t.replies[1].after, 1); // (after the turn's one call)
  });
});
