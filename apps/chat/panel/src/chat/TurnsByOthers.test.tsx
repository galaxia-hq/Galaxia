// A turn a message not the user's started -- another actor's, a coordinator agent's, an app's notice, a watch's news --
// as the page draws it: never a turn of the user's (Turn.tsx's byActor), its message an actor message's row (Bubble.tsx).
import { act } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { loadVendored } from "@galaxia/ui/testing";
import { foldsOf } from "./store";
import { AT, showEveryKind, testPage, turn } from "./testing";

const NOW = AT + 3600;
const turns = (n: number) => Array.from({ length: n }, (_, i) => turn(i));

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

describe("a turn not the user's", () => {
  it("draws a turn a message not the user's started -- another actor's, a coordinator's, an app's notice, a watch's news -- with none of a user's head: no count, files, click or fold, its replies shown", () => {
    const by = (from: "actor" | "coordinator", text: string) => ({
      sender: { from, id: null, name: null, text },
      text,
    });
    const ts = turns(8);
    ts[4] = turn(4, by("coordinator", "Rebase onto main."));
    ts[5] = turn(5, {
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
    ts[6] = turn(6, {
      text: "Update (watch 3): actor abc is done: its turn is over.",
      sender: { from: "update", id: "abc", name: null, how: "its turn is over", watch: 3, text: "" },
    });
    ts[7] = turn(7, by("actor", "Done with the parser."));
    const { page } = testPage(ts);
    const node = page.draw();
    const kind: Record<number, [string, string]> = {
      4: ["fl-user crew msg", "Actor message:"],
      5: ["fl-user crew msg notice", "Notice:"],
      6: ["fl-user crew msg update", "Notice:"],
      7: ["fl-user crew msg", "Actor message:"],
    };
    for (const n of [4, 5, 6, 7]) {
      const t = node.querySelector(`#fl-turn-${n}`)!;
      expect(t.className).toBe(n === 7 ? "fl-turn on" : "fl-turn"); // whole: nothing folds it, never its message "shown"
      const head = t.querySelector(":scope > .fl-head")!;
      expect(head.className).toBe("fl-head by-actor");
      const message = head.querySelector(":scope > .fl-user")!;
      expect([message.tagName, message.getAttribute("role"), message.className]).toEqual(["DIV", null, kind[n][0]]);
      expect(message.querySelector("details.fl-reply.actor-msg summary .lbl")!.textContent).toBe(kind[n][1]);
      expect(t.querySelectorAll(".fl-count, .files-mark, .fl-fold-btn, .fl-files-btn")).toHaveLength(0);
      expect(t.querySelector(`#fl-m-${n}-0 .md`)!.textContent!.trim()).toBe(`Answer ${n}`); // its reply shown
    }
    // a click on it opens the message alone: no files of the turn shown
    act(() => node.querySelector<HTMLElement>("#fl-turn-4 .fl-head > .fl-user")!.click());
    expect(foldsOf(page.feed.key).getState().filesAt).toBeNull();
  });
});
