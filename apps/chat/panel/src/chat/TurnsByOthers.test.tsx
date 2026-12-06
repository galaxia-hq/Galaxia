// A turn a message not the user's started, and one given to the agent as a turn ran, as the page draws them: a turn
// another actor, a coordinator agent, an app's notice or a watch's news started drawn as the user's -- its message in a
// bubble with who it is from, folded as the user's, a click on it showing it (Turn.tsx, Bubble.tsx's OtherWords);
// another's message given as a turn ran, a row among its replies (Reply.tsx's RECEIVED), folded behind its + with the
// rest.
import { act } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { actorOf, gathererOf, homeOf, replyOf } from "../core/api/testing";
import { loadVendored } from "@galaxia/ui/testing";
import { ACTOR, AT, showEveryKind, testPage, turn } from "./testing";
import type { Actor } from "./types";

const NOW = AT + 3600;
const HELPER: Actor = actorOf("abc12345-6789", { avatar: "animal/owl", name: { text: "Fixer", by: "user" } });
const turns = (n: number) => Array.from({ length: n }, (_, i) => turn(i));
const home = () => homeOf({ now: AT, gatherers: [gathererOf("g", { agents: [ACTOR, HELPER] })] });

beforeAll(() => loadVendored());
beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(NOW * 1000);
  showEveryKind();
});
afterEach(() => {
  vi.useRealTimers();
  document.body.replaceChildren();
});

const by = (from: "actor" | "coordinator", text: string, id: string | null = null) => ({
  sender: { from, id, name: null, text },
  text,
});

describe("a turn not the user's", () => {
  it("draws a turn another agent started as the user's: a bubble with its sender's avatar and name, its files button, folded as the user's and shown by a click", () => {
    const ts = turns(8);
    ts[4] = turn(4, by("coordinator", "Rebase onto main."));
    ts[7] = turn(7, by("actor", "Done with the parser.", "abc12345-6789"));
    const { page } = testPage(ts, { home: home() });
    const node = page.draw();
    // before the latest two answered: folded to its message, as the user's turns are
    expect(node.querySelector("#fl-turn-4")!.className).toBe("fl-turn folded");
    expect(node.querySelector("#fl-turn-7")!.className).toBe("fl-turn on");
    for (const [n, name, words] of [
      [4, "Coordinator agent", "Rebase onto main."],
      [7, "Fixer", "Done with the parser."],
    ] as const) {
      const head = node.querySelector(`#fl-turn-${n} > .fl-head`)!;
      expect(head.className).toBe("fl-head by-other");
      const bubble = head.querySelector(":scope > .fl-user")!;
      expect(bubble.className).toBe("fl-user other agent");
      expect(bubble.querySelector(".other-from")!.textContent).toBe(name);
      expect(bubble.querySelector(".other-words")!.textContent).toBe(words);
      expect(bubble.querySelector("details.actor-msg")).toBeNull(); // (no row: the turn's own message)
      expect(head.querySelector(".fl-files-btn")).not.toBeNull();
    }
    // its sender's avatar beside it (Bubble.tsx's FaceDot): Fixer's owl; no picture of the coordinator here, its dot
    const face = node.querySelector("#fl-turn-7 .fl-user.other > .dot.face img")!;
    expect(face.getAttribute("src")).toContain("owl");
    expect(node.querySelector("#fl-turn-4 .fl-user.other > .dot")!.textContent).toBe("●");
    // a click on an earlier one shows it whole; the latest takes none
    const folded = node.querySelector<HTMLElement>("#fl-turn-4 .fl-head > .fl-user")!;
    expect([folded.getAttribute("role"), folded.getAttribute("aria-expanded")]).toEqual(["button", "false"]);
    expect(node.querySelector("#fl-turn-4 .fl-reply")).toBeNull();
    act(() => folded.click());
    expect(node.querySelector("#fl-turn-4")!.className).toBe("fl-turn shown");
    expect(node.querySelector("#fl-m-4-0 .md")!.textContent!.trim()).toBe("Answer 4");
    expect(node.querySelector("#fl-turn-7 .fl-head > .fl-user")!.getAttribute("role")).toBeNull();
  });

  it("draws a turn an app's notice or a watch's news started as the user's too: a bubble with the notices' mark, who it is from, its files button, folded and shown by a click", () => {
    const ts = turns(8);
    ts[4] = turn(4, {
      text: "Background command ended.",
      sender: {
        from: "app",
        id: "executor",
        name: null,
        kind: "command_ended",
        fields: {},
        text: "Background command ended.",
      },
    });
    ts[5] = turn(5, {
      text: "Update (watch 3): actor abc is done: its turn is over.",
      sender: { from: "update", id: "abc", name: null, how: "its turn is over", watch: 3, text: "" },
    });
    const { page } = testPage(ts);
    const node = page.draw();
    for (const [n, from] of [
      [4, "Executor"],
      [5, "Galaxia (watch 3) · Actor abc is done · its turn is over"],
    ] as const) {
      const t = node.querySelector(`#fl-turn-${n}`)!;
      expect(t.className).toBe("fl-turn folded"); // before the latest two answered: folded, as the user's are
      const head = t.querySelector(":scope > .fl-head")!;
      expect(head.className).toBe("fl-head by-other");
      const message = head.querySelector<HTMLElement>(":scope > .fl-user")!;
      expect([message.tagName, message.getAttribute("role"), message.className]).toEqual([
        "DIV",
        "button",
        "fl-user other notice",
      ]);
      expect(message.querySelector(".other-from")!.textContent).toContain(from);
      expect(message.querySelector("details")).toBeNull(); // (no row: the turn's own message)
      expect(head.querySelector(".fl-files-btn")).not.toBeNull();
      act(() => message.click());
      expect(t.className).toBe("fl-turn shown");
      expect(t.querySelector(`#fl-m-${n}-0 .md`)!.textContent!.trim()).toBe(`Answer ${n}`); // its reply shown
    }
  });
});

describe("a message given as a turn ran", () => {
  it("draws another agent's message, an app's notice or a watch's news given as the turn ran as a row of it, where it came, folded behind its + with the rest", () => {
    const text = (s: string) => replyOf({ kind: "text", text: s });
    const coordinator = { from: "coordinator", id: null, name: null, text: "Also check b.py.\nThen report." };
    const app = {
      from: "app",
      id: "executor",
      name: null,
      kind: "command_ended",
      fields: {},
      text: "Background command ended.",
    };
    const news = { from: "update", id: "abc12345-6789", name: null, how: "its turn is over", watch: 3, text: "" };
    const { page } = testPage(
      [
        turn(0, {
          replies: [
            text("Reading a.py."),
            replyOf({ kind: "received", sender: coordinator }),
            text("Reading b.py."),
            replyOf({ kind: "received", sender: app }),
            replyOf({ kind: "received", sender: news }),
            text("Both read."),
          ],
        }),
      ],
      { home: home() },
    );
    const node = page.draw();
    // one turn: no turn of its own for any of them
    expect(node.querySelectorAll(".fl-turn")).toHaveLength(1);
    // the steps before the last message, 5: the first 3 behind the +, the latest 2 shown
    const more = node.querySelector<HTMLElement>("#fl-turn-0 .fl-more")!;
    expect(more.textContent).toBe("+3 earlier messages");
    expect(node.querySelector("#fl-r-0-1")).toBeNull();
    expect(node.querySelector("#fl-r-0-3.actor-msg.notice summary .lbl")!.textContent).toBe("Notice:");
    expect(node.querySelector("#fl-r-0-4.actor-msg.notice summary .first")!.textContent).toBe(
      "Fixer is done · its turn is over",
    );
    act(() => more.click());
    const row = node.querySelector<HTMLDetailsElement>("#fl-r-0-1")!;
    expect(row.className).toBe("fl-reply actor-msg");
    expect(row.querySelector("summary .lbl")!.textContent).toBe("Actor message:");
    expect(row.querySelector("summary .first")!.textContent).toBe("Also check b.py.");
    expect(row.querySelector(".msg-route")!.textContent).toBe("From Coordinator agent to this actor");
    // in the order they came, among the agent's own
    expect([...node.querySelectorAll("#fl-turn-0 .fl-minor > details")].map((d) => d.id)).toEqual([
      "fl-r-0-0",
      "fl-r-0-1",
      "fl-r-0-2",
      "fl-r-0-3",
      "fl-r-0-4",
    ]);
  });
});
