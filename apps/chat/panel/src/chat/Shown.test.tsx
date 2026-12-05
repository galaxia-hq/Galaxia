// What the Chat view's conversation shows of each turn, as the reader asks: its files under its message, on a click on it
// (a folded turn opened with them; again, the files alone folded); the agent's messages, thoughts and commands as the
// switches on top say, the commands among the messages in the order they came; every turn folded or shown whole at once.
import { act } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { commandOf, replyOf, turnFileOf } from "../core/api/testing";
import { loadVendored } from "@galaxia/ui/testing";
import { filesClient, filesKey } from "./files";
import { useShown } from "./shown";
import { foldsOf } from "./store";
import { AT, testPage, turn, withTurns } from "./testing";
import { filesOfTurn } from "./TurnFiles";

const NOW = AT + 3600;
const turns = (n: number) => Array.from({ length: n }, (_, i) => turn(i));
/** The turns drawn: each in its item box of the list (react-virtuoso's). */
const drawnTurns = (node: HTMLElement) => [...node.querySelectorAll(".fl-item > .fl-turn")];

beforeAll(() => loadVendored());
beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(NOW * 1000);
  localStorage.clear();
  useShown.setState({ on: { messages: true, thoughts: true, commands: false } });
  filesClient.clear();
});
afterEach(() => {
  vi.useRealTimers();
  document.body.replaceChildren();
});

describe("what a turn shows", () => {
  it("shows a turn's files under its message on a click, a folded turn opened with them; again, the files alone fold", () => {
    const ts = turns(5);
    const { page } = testPage(ts);
    const files = (n: number) => ({
      ...withTurns(ts).data!,
      turn: n,
      files: [turnFileOf("/home/u/app/a.ts", { kinds: ["edit"] }), turnFileOf("/home/u/app/b.ts", { kinds: ["read"] })],
    });
    filesClient.setQueryData(filesKey(filesOfTurn(page.feed, 1)), files(1));
    const node = page.draw();
    const message = () => node.querySelector<HTMLElement>("#fl-turn-1 .fl-head > .fl-user")!;
    act(() => message().click());
    expect(node.querySelector("#fl-turn-1")!.className).toBe("fl-turn shown"); // opened with them
    expect(message().getAttribute("aria-expanded")).toBe("true");
    expect(message().getAttribute("title")).toBe("Fold this turn's files");
    const box = node.querySelector("#fl-turn-1 > .fl-files")!;
    expect(box.querySelector(".fl-files-h > .n")!.textContent).toBe("2 files");
    expect([...box.querySelectorAll(".fl-file .name")].map((n) => n.textContent)).toEqual(["a.ts", "b.ts"]);
    // a file clicked: picked, by its turn; the files folded: it closed with them
    act(() => box.querySelector<HTMLElement>(".fl-file")!.click());
    expect(foldsOf(page.feed.key).getState().sel).toEqual({ n: 1, path: "/home/u/app/a.ts" });
    act(() => message().click());
    expect(node.querySelector("#fl-turn-1 > .fl-files")).toBeNull();
    expect(node.querySelector("#fl-turn-1")!.className).toBe("fl-turn shown"); // the turn stays open
    expect(foldsOf(page.feed.key).getState().sel).toBeNull();
    // the latest's: the page's files until its own come
    act(() => node.querySelector<HTMLElement>("#fl-turn-4 .fl-head > .fl-user")!.click());
    expect(node.querySelector("#fl-turn-4 .fl-files .fv-note")!.textContent).toBe(
      "The agent touched no files in this turn.",
    );
    act(() => node.querySelector<HTMLElement>("#fl-turn-4 .fl-files-x")!.click());
    expect(node.querySelector("#fl-turn-4 .fl-files")).toBeNull();
  });

  it("shows what the switches on top say: the messages, the thoughts, the commands among them in order", () => {
    const t = turn(0, {
      calls: 2,
      replies: [
        replyOf({ kind: "thinking", texts: ["Let me look."], after: 0 }),
        replyOf({ kind: "text", text: "Looked.", after: 1 }),
        replyOf({ kind: "text", text: "Done.", after: 2 }),
      ],
    });
    const { page } = testPage([t]);
    const d = { ...withTurns([t]).data!, turn: 0, commands: [commandOf("ls"), commandOf("cat a", { error: true })] };
    filesClient.setQueryData(filesKey(filesOfTurn(page.feed, 0)), d);
    const node = page.draw();
    const steps = () =>
      [...node.querySelectorAll("#fl-turn-0 .fl-reply")].map((n) => n.querySelector(".first")!.textContent);
    expect(steps()).toEqual(["Let me look.", "Looked.", "Done."]);
    act(() => useShown.getState().set("commands", true));
    // more than a few before its last message: the earlier behind its +
    expect(steps()).toEqual(["Looked.", "cat a", "Done."]);
    const more = node.querySelector<HTMLButtonElement>("#fl-turn-0 .fl-more")!;
    expect(more.textContent).toBe("+1 earlier message and 1 command");
    act(() => more.click());
    expect(steps()).toEqual(["Let me look.", "ls", "Looked.", "cat a", "Done."]);
    expect(node.querySelector("#fl-cmd-0-1 .lbl")!.textContent).toBe("Failed:");
    act(() => useShown.getState().set("thoughts", false));
    expect(steps()).toEqual(["ls", "Looked.", "cat a", "Done."]);
    act(() => useShown.getState().set("messages", false));
    expect(steps()).toEqual(["ls", "cat a"]);
    expect(JSON.parse(localStorage.getItem("ag-platform-chat-shown")!)).toEqual({
      messages: false,
      thoughts: false,
      commands: true,
    });
  });

  it("folds every earlier turn, or shows every turn whole, at once", () => {
    const replies = [0, 1, 2, 3].map((i) => replyOf({ kind: "text", text: `on the way ${i}` }));
    const ts = turns(5).map((t) => ({ ...t, replies: [...replies, replyOf({ kind: "text", text: "Done." })] }));
    const { page } = testPage(ts);
    const node = page.draw();
    const classes = () => drawnTurns(node).map((t) => t.className);
    expect(classes()).toEqual(["fl-turn folded", "fl-turn folded", "fl-turn folded", "fl-turn", "fl-turn on"]);
    act(() => foldsOf(page.feed.key).getState().expandAll());
    expect(classes()).toEqual(["fl-turn shown", "fl-turn shown", "fl-turn shown", "fl-turn shown", "fl-turn on"]);
    expect(node.querySelector("#fl-turn-4 .fl-more")!.textContent).toBe("−2 earlier messages"); // all its messages
    act(() => foldsOf(page.feed.key).getState().collapseAll());
    expect(classes()).toEqual(["fl-turn folded", "fl-turn folded", "fl-turn folded", "fl-turn folded", "fl-turn on"]);
    expect(node.querySelector("#fl-turn-4 .fl-more")!.textContent).toBe("+2 earlier messages");
  });
});
