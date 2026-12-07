// The list in React, drawn by its mount from a view-model, with a host standing in for the page: what it draws, what a
// press calls, and that a row stays the same element -- in focus -- as the list is drawn again.
import { fireEvent } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { avatarSrc } from "@galaxia/ui/stage/model";
import type { ListHost } from "./host";
import { buildList } from "./model";
import { drawList } from "./mount";
import { actor, app, ctxOf, gatherer, viewOf } from "./testing";

const span = (cls: string) => Object.assign(document.createElement("span"), { className: cls });
/** A host with every call recorded (`calls`), building plain nodes where the page builds its own. */
function hostOf(more: Partial<ListHost> = {}): ListHost {
  const calls: Record<string, ReturnType<typeof vi.fn>> = {};
  const base: Partial<ListHost> = {
    snapshot: false,
    hovers: () => true,
    besideKey: "⌘",
    harnessName: () => "Harness",
    ago: () => "1m ago",
    nameNote: () => "",
    taskKind: (k) => k || "",
    avatarSrc: (a) => avatarSrc(a),
    outsideCan: () => false,
    aloneMenu: () => null,
    listButtons: () => ({ mode: "list", hidden: false, pane: false }),
    iconPath: () => "M2 2h12",
    startMenu: () => ({
      key: "start:g",
      busy: false,
      off: false,
      title: "New in g",
      label: "New in g",
      head: "New in g",
      items: [{ text: "Claude Code", run: () => {} }],
    }),
    gathererMore: () => ({ head: "g", items: [{ text: "Hide", run: () => {} }] }),
    newForm: () => document.createElement("form"),
    formAt: () => "",
    harnessLogo: () => span("logo"),
    appFace: () => span("logo app-face"),
    appMark: () => span("t-app"),
    icon: () => span("icon"),
    saveIcon: () => span("bookmark"),
    hideIcon: () => span("hide"),
    closeIcon: () => span("x"),
    crew: () => null,
    adds: () => null,
    contributed: () => [],
    taskContributed: () => [],
    badges: () => [],
    contributionIcon: () => null,
    addMenu: () => null,
    renaming: () => null,
    folderEditing: () => null,
    closeAsk: () => ({ said: "closes it", where: "g" }),
    ...more,
  };
  return new Proxy(base, {
    get: (t, k: string) => (k === "calls" ? calls : k in t ? t[k as keyof ListHost] : (calls[k] ??= vi.fn())),
  }) as ListHost;
}
const calls = (host: ListHost) => (host as unknown as { calls: Record<string, ReturnType<typeof vi.fn>> }).calls;

let box: HTMLElement;
afterEach(() => box?.remove());
function draw(home: Parameters<typeof ctxOf>[0], host: ListHost, view = viewOf()) {
  box ??= document.createElement("aside");
  if (!box.isConnected) document.body.append(box);
  drawList(box, buildList(ctxOf(home, { apps: { g: [app("g", "i1", { title: "Shop" })] } }), view), host);
  return box;
}

describe("a group's and a folder's counts", () => {
  const chips = (el: Element | null) =>
    [...(el?.querySelectorAll(".count") || [])].map((c) => [c.className, c.textContent, c.getAttribute("title")]);
  it("draw every state the top bar does, a coordinator agent over the folder counted, idle only when nothing else is", () => {
    const g = gatherer("g", [
      actor("g", "r", { status: "running" }),
      actor("g", "b", { status: "background" }),
      actor("g", "i", {}),
      actor("g", "k", { role: "coordinator", over: "folder:1", status: "running" }),
      actor("g", "q", { status: "asking" }), // at the group's top
    ]);
    const folders = { g: { folders: [{ id: 1, parent: null, name: "F" }], filed: { r: 1, b: 1, i: 1 } } };
    const aside = draw({ gatherers: [g], folders }, hostOf());
    expect(chips(aside.querySelector(".folder-line"))).toEqual([
      ["count running", "2", "2 of 4 agents running"],
      ["count background", "1", "1 of 4 agents running in the background"],
    ]);
    expect(chips(aside.querySelector(".gatherer-row")).map(([cls, n]) => [cls, n])).toEqual([
      ["count asking", "1"],
      ["count running", "2"],
      ["count background", "1"],
    ]);
    const idle = gatherer("g", [actor("g", "i", {})]);
    const at = draw({ gatherers: [idle], folders: { g: { ...folders.g, filed: { i: 1 } } } }, hostOf());
    expect(chips(at.querySelector(".folder-line"))).toEqual([["count idle", "1", "1 of 1 agent idle"]]);
  });
});

describe("the list in React", () => {
  const a1 = actor("g", "a1", { name: { text: "Parser", by: "user" }, created: 2 }),
    a2 = actor("g", "a2", { last_user_message: "fix it", created: 1, status: "running" });
  const home = { gatherers: [gatherer("g", [a1, a2])] };

  it("draws the head, a gatherer's row with its counts and buttons, and its rows each a box of buttons", () => {
    const host = hostOf();
    const aside = draw(home, host);
    expect(aside.querySelector(".aside-head h2")?.textContent).toBe("Agents");
    expect(aside.querySelector(".gatherer-row .gname")?.textContent).toBe("g");
    expect(aside.querySelector(".gatherer-row .count")?.textContent).toBe("1"); // one running
    expect([...aside.querySelectorAll(".g-acts > *")].map((n) => n.className)).toEqual([
      "act start new-actor new-more",
      "act row-more",
    ]);
    const rows = [...aside.querySelectorAll("div.agent")];
    expect(rows.map((r) => r.getAttribute("data-key"))).toEqual(["g/a1", "g/a2", "g/app:i1"]);
    expect(rows.map((r) => r.querySelector(":scope > button.a-main .name")?.className)).toEqual([
      "name",
      "name unnamed",
      "name",
    ]);
    expect(rows[1].querySelector(":scope > .a-main > .dot")?.getAttribute("aria-label")).toBe("Running");
    // its own buttons beside its main one, real buttons each with its name: none inside another
    expect(rows[0].querySelector(":scope > .a-acts > button.save-btn")?.getAttribute("aria-label")).toBe(
      "Save for later",
    );
    expect(aside.querySelectorAll("button button, [role=button]")).toHaveLength(0);
  });

  it("offers in a task's menu what apps offer at the point `task`, for that task", () => {
    const tasked = { ...home, tasks: { g: { tasks: [{ id: 3, name: "Pair" }], tasked: { a1: 3, a2: 3 } } } };
    expect(draw(tasked, hostOf()).querySelector('[data-key="g/task:3"] .row-more')).toBeNull(); // none offered
    const run = vi.fn(() => Promise.resolve(null));
    const host = hostOf({
      taskContributed: (_g, r) =>
        r.t.id === 3 ? [{ app: "box", label: "Box", command: "go", title: "Run it elsewhere", icon: "play", run }] : [],
    });
    const more = draw(tasked, host).querySelector('[data-key="g/task:3"] > .a-acts > .row-more');
    expect(more?.getAttribute("aria-label")).toBe("Apps' commands");
  });

  it("calls the page for a press: a row shows its actor, its bookmark saves it, its caret folds its gatherer", () => {
    const host = hostOf();
    const aside = draw(home, host);
    fireEvent.click(aside.querySelector('[data-key="g/a1"] > .a-main')!);
    expect(calls(host).pick).toHaveBeenCalledWith("g", "a1", expect.anything());
    fireEvent.click(aside.querySelector('[data-key="g/a1"] .save-btn')!);
    expect(calls(host).setSaved).toHaveBeenCalledWith("g", a1, true);
    expect(calls(host).pick).toHaveBeenCalledTimes(1); // its own button: not the row's
    fireEvent.click(aside.querySelector('[data-key="g/a1"] > .a-main')!, { shiftKey: true });
    expect(calls(host).togglePick).toHaveBeenCalledWith(home.gatherers[0], a1);
    fireEvent.click(aside.querySelector(".gatherer-row .name")!);
    expect(calls(host).toggleGatherer).toHaveBeenCalledWith("g");
  });

  it("keeps each row the same element as the list is drawn again: in focus, it stays so", () => {
    const host = hostOf();
    const aside = draw(home, host);
    const row = aside.querySelector<HTMLElement>('[data-key="g/a2"]')!;
    const main = row.querySelector<HTMLElement>(":scope > .a-main")!;
    main.focus();
    const later = { gatherers: [gatherer("g", [a1, { ...a2, status: "idle" }])] };
    draw(later, host);
    expect(aside.querySelector('[data-key="g/a2"]')).toBe(row);
    expect(document.activeElement).toBe(main);
    expect(main.querySelector(":scope > .dot")?.getAttribute("aria-label")).toBe("Idle");
  });

  it("names a row in a box in its place, its main part a div then; the box typed in and ended through the page", () => {
    let value = "Parser";
    const host = hostOf({
      renaming: () => ({ value, placeholder: "Name this actor", label: "This actor's name" }),
      nameTyped: (v: string) => void (value = v),
    });
    const aside = draw(home, host, viewOf({ renaming: { g: "g", c: "a1" } }));
    const box = aside.querySelector<HTMLInputElement>(
      'div.agent.renaming[data-key="g/a1"] > div.a-main input.name-box',
    )!;
    expect(box.value).toBe("Parser");
    fireEvent.input(box, { target: { value: "Lexer" } });
    expect(value).toBe("Lexer");
    fireEvent.keyDown(box, { key: "Enter" });
    expect(calls(host).endRename).toHaveBeenCalledWith(true);
  });

  it("folds a box's closed actors under a line, and opens them", () => {
    const shut = actor("g", "s", { status: "closed" });
    const host = hostOf();
    const aside = draw({ gatherers: [gatherer("g", [a1, shut])] }, host);
    const fold = aside.querySelector<HTMLElement>(".fold-line")!;
    expect(fold.textContent).toBe("▸ 1 closed");
    expect(aside.querySelector('[data-key="g/s"]')).toBeNull();
    fireEvent.click(fold);
    expect(calls(host).toggleFold).toHaveBeenCalledWith("Closed", "g");
    draw(
      { gatherers: [gatherer("g", [a1, shut])] },
      host,
      viewOf({ foldOpen: { Closed: new Set(["g"]), Saved: new Set() } }),
    );
    expect(aside.querySelector(".fold-line")?.textContent).toBe("▾ 1 closed");
    expect(aside.querySelector('[data-key="g/s"]')).not.toBeNull();
  });
});
