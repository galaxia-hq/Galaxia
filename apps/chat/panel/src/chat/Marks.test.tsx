// Each line's mark, where its dot goes: the agent's messages its avatar; a message between actors its writer's -- the
// sender's, a coordinator's in its hexagon, the actor's own for one it sent; a thought, a command, a notice their own
// marks; an actor with no picture its dot.
import { afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { actorOf, gathererOf, homeOf, replyOf, sentMessageOf } from "../core/api/testing";
import { loadVendored } from "@galaxia/ui/testing";
import { ACTOR, AT, showEveryKind, testPage, turn } from "./testing";
import type { Actor, Turn } from "./types";

const HELPER: Actor = actorOf("abc12345-6789", { avatar: "animal/owl", name: { text: "Fixer", by: "user" } });
const BARE: Actor = actorOf("bbb12345-0000", { avatar: null, name: { text: "Plain", by: "user" } });
const COORDINATOR: Actor = actorOf("zz-1", { role: "coordinator", avatar: "animal/koala" });

beforeAll(() => loadVendored());
beforeEach(() => showEveryKind());
afterEach(() => document.body.replaceChildren());

function drawn(turns: Turn[], agents: Actor[] = [ACTOR, HELPER, BARE, COORDINATOR]) {
  return testPage(turns, { home: homeOf({ now: AT, gatherers: [gathererOf("g", { agents })] }) }).page.draw();
}
/** a line's mark: its picture's name (the avatar's file), else its dot's character */
const mark = (row: Element) => {
  const dot = row.querySelector("summary > .dot")!;
  const img = dot.querySelector("img");
  return img
    ? `face:${img.getAttribute("src")!.match(/(owl|koala|fox)/)?.[1] ?? img.getAttribute("src")}`
    : dot.textContent;
};

describe("a line's mark", () => {
  it("is the agent's avatar on its messages, a thought's dot on its thinking, a command's its own", () => {
    const node = drawn([
      turn(0, {
        replies: [
          replyOf({ kind: "thinking", texts: ["Plan first"] }),
          replyOf({ kind: "text", text: "Reading it." }),
          replyOf({ kind: "text", text: "Done." }),
        ],
      }),
    ]);
    const rows = [...node.querySelectorAll("#fl-turn-0 details.fl-reply")];
    expect(rows.map(mark)).toEqual(["●", "face:fox", "face:fox"]);
    expect(rows[1].querySelector(".dot")!.className).toBe("dot face");
    expect(rows[1].querySelector("img")!.getAttribute("alt")).toBe(""); // (its words say it: no name read out twice)
  });

  it("is a message's writer's avatar between actors: the sender's, a coordinator's, the actor's own for one it sent", () => {
    const from = (id: string, coordinator = false) => ({
      sender: { from: coordinator ? "coordinator" : "actor", id, name: null, text: "Hi." },
    });
    const node = drawn([
      turn(0, { text: "Message from actor abc12345-6789:\n\nHi.", ...from("abc12345-6789") }),
      turn(1, { text: "From the coordinator agent: Hi.", ...from("zz-1", true) }),
      turn(2, { text: "Message from actor bbb12345-0000:\n\nHi.", ...from("bbb12345-0000") }),
      turn(3, { sent: [sentMessageOf("Please review.", { kind: "send", to: "abc12345-6789" })] }),
    ]);
    const heads = [0, 1, 2].map((n) => node.querySelector(`#fl-turn-${n} details.actor-msg`)!);
    expect(heads.map(mark)).toEqual(["face:owl", "face:koala", "●"]); // (one with no picture: its dot)
    expect(mark(node.querySelector("#fl-turn-3 > details.actor-msg")!)).toBe("face:fox"); // (it wrote it)
  });

  it("keeps a notice's square: a watch's news is no actor's words", () => {
    const told = { from: "update", id: "abc12345-6789", name: null, how: "its turn is over", watch: 3, text: "" };
    const node = drawn([turn(0, { text: "Update (watch 3): done.", sender: told })]);
    expect(mark(node.querySelector("#fl-turn-0 details.actor-msg.notice")!)).toBe("■");
  });
});
