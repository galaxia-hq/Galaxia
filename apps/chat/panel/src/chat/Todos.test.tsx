// (step 30) The actor's own list of what it plans to do, under the latest turn (Todos.tsx): at work, each item as its
// task tools left it, a long list folded round the item at work; its turn over, one line that opens it; a list left from
// an earlier turn not shown.
import { act } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { loadVendored } from "@galaxia/ui/testing";
import { ACTOR, AT, chatView, now, testPage, turn } from "./testing";
import { shownOf, TODOS_SHOWN, todosOf, type TodoItem } from "./Todos";
import type { Actor } from "./types";

beforeAll(() => loadVendored());
afterEach(() => document.body.replaceChildren());

const item = (id: string, text: string, status = "pending", activeForm: string | null = null): TodoItem => ({
  id,
  text,
  active_form: activeForm,
  status,
});
const LIST = [
  item("1", "Read the code", "completed"),
  item("2", "Write it", "in_progress", "Writing it"),
  item("3", "Test it"),
];

/** The page with two turns, the latest at work or done, the actor's list as `todos` changed at `todosAt`. */
function drawn(state: "working" | "done", todos: TodoItem[], todosAt: number) {
  const ts = [turn(0), turn(1)];
  const info = { ...ACTOR, todos, todos_at: todosAt } as Actor;
  const { page } = testPage(ts, { view: chatView(ts, { current: now(ts, state) }), info });
  return page.draw();
}

describe("Todos", () => {
  it("lists each item at work as its task tools left it: done, what it says as it does it, to do", () => {
    const node = drawn("working", LIST, AT + 70);
    const items = [...node.querySelectorAll("#fl-turn-1 .fl-todos .todo")];
    expect(items.map((i) => [i.className, i.textContent])).toEqual([
      ["todo completed", "\u2714Read the code"],
      ["todo in_progress", "\u25FCWriting it"],
      ["todo pending", "\u25FBTest it"],
    ]);
    expect(node.querySelector("#fl-turn-0 .fl-todos")).toBeNull(); // (the latest turn's alone)
  });

  it("its turn over, says it in one line that opens it", () => {
    const node = drawn("done", LIST, AT + 70);
    const line = node.querySelector<HTMLButtonElement>(".fl-todos .todos-line")!;
    expect(line.textContent).toBe("Tasks \u00b7 1 of 3 done");
    expect(node.querySelector(".fl-todos .todo")).toBeNull();
    act(() => line.click());
    expect(node.querySelectorAll(".fl-todos .todo").length).toBe(3);
    expect(node.querySelector(".fl-todos .todo.in_progress")!.textContent).toBe("\u25FCWrite it"); // (at work no more)
  });

  it("shows none a turn did not change, nor an empty list", () => {
    expect(drawn("working", LIST, AT + 10).querySelector(".fl-todos")).toBeNull(); // changed in turn 0 (began AT)
    expect(drawn("working", [], AT + 70).querySelector(".fl-todos")).toBeNull();
    expect(todosOf({ todos: LIST, todos_at: null } as unknown as Actor, AT)).toBeNull();
  });

  it("folds a long list round the item at work, the rest a click away", () => {
    const long = Array.from({ length: 12 }, (_, n) =>
      item(String(n + 1), `Step ${n + 1}`, n < 7 ? "completed" : n === 7 ? "in_progress" : "pending"),
    );
    expect(shownOf(long)).toEqual({ from: 5, to: 5 + TODOS_SHOWN });
    const node = drawn("working", long, AT + 70);
    expect(node.querySelectorAll(".fl-todos .todo").length).toBe(TODOS_SHOWN);
    const more = node.querySelector<HTMLButtonElement>(".fl-todos .todos-more")!;
    expect(more.textContent).toBe("7 of 12 done \u00b7 show all 12");
    act(() => more.click());
    expect(node.querySelectorAll(".fl-todos .todo").length).toBe(12);
  });
});
