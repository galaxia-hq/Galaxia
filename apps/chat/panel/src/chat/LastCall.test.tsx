// The turn's latest call under its messages as the agent works: its row kept as the agent thinks after it and put to
// its next call -- not taken away and drawn again at every call, the conversation moved by a line as it follows its end
// (Reply.tsx's useLastCall); among the commands where they show, drawn as their latest before they are fetched with it.
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { callRunOf, commandOf, replyOf } from "../core/api/testing";
import { loadVendored } from "@galaxia/ui/testing";
import { useShown } from "./shown";
import { AT, chatView, now, showEveryKind, testPage, turn } from "./testing";

beforeAll(() => loadVendored());
beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime((AT + 3600) * 1000);
  showEveryKind();
});
afterEach(() => {
  vi.useRealTimers();
  document.body.replaceChildren();
});

describe("the latest call", () => {
  it("keeps the latest call's row while the agent thinks after it, until it calls again or says something else", () => {
    const thought = (...texts: string[]) => replyOf({ kind: "thinking", texts });
    const at = (over: Parameters<typeof turn>[1], state: "working" | "done" = "working") => {
      const ts = [turn(0), turn(1, { replies: [thought("Read it.")], calls: 1, ...over })];
      return { view: chatView(ts, { current: now(ts, state) }) };
    };
    const { page } = testPage([turn(0)]);
    const row = (node: HTMLElement) => node.querySelector("#fl-turn-1 details.fl-reply.call");
    const said = (node: HTMLElement) => row(node)?.querySelector("summary")!.textContent ?? null;
    const node = page.draw(at({ last: callRunOf("cat a.py", { id: "c1", running: true }) }));
    expect(said(node)).toBe("●Running:cat a.py");
    const drawn = row(node);
    // its thinking follows it (the view's `last` gone): the row kept, the call over
    page.draw(at({ replies: [thought("Read it.", "It reads the box once.")] }));
    expect(said(node)).toBe("●Ran:cat a.py");
    expect(row(node)!.querySelector(".dot")!.className).toBe("dot ok");
    // its next call: put in the same row
    page.draw(at({ replies: [thought("Read it.", "Now grep.")], calls: 2, last: callRunOf("grep box", { id: "c2" }) }));
    expect(said(node)).toBe("●Ran:grep box");
    expect(row(node)).toBe(drawn);
    expect(node.querySelectorAll("#fl-turn-1 details.fl-reply.call")).toHaveLength(1);
    // a message after it: no row
    const message = replyOf({ kind: "text", text: "Found it." });
    page.draw(at({ replies: [thought("Read it."), message], calls: 2 }));
    expect(row(node)).toBeNull();
    // nor once the turn is over
    page.draw(at({ replies: [thought("Read it."), message], calls: 3, last: callRunOf("ls", { id: "c3" }) }));
    expect(said(node)).toBe("●Ran:ls");
    page.draw(at({ replies: [thought("Read it.", "Done."), message], calls: 3 }, "done"));
    expect(row(node)).toBeNull();
  });

  it("draws the latest call among the commands shown before they are fetched again with it: the same row once they are", () => {
    useShown.setState({ on: { ...useShown.getState().on, commands: true }, hiddenCmds: new Set() });
    const ls = commandOf("ls", { call: { view: { shape: "shell", command: "ls" } } }),
      make = commandOf("make", { call: { view: { shape: "shell", command: "make" } }, running: true });
    const at = (commands: (typeof ls)[]) => {
      const ts = [
        turn(0),
        turn(1, { replies: [], calls: 2, last: callRunOf("make", { id: "m", call: make.call, running: true }) }),
      ];
      return {
        view: chatView(ts, { current: now(ts, "working") }),
        data: { turns: ts, turn: 1, files: [], commands, home: "/home/u" },
        running: true, // (the actor runs: its commands under way drawn running)
      };
    };
    const { page } = testPage([turn(0)]);
    const node = page.draw(at([ls])); // (fetched before its latest call)
    const steps = () => [...node.querySelectorAll("#fl-turn-1 details.fl-reply.call")].map((n) => n.id);
    expect(steps()).toEqual(["fl-cmd-1-0", "fl-cmd-1-1"]); // not under them
    const drawn = node.querySelector("#fl-cmd-1-1")!;
    expect(drawn.querySelector("summary .lbl")!.textContent).toBe("Running:");
    page.draw(at([ls, make]));
    expect(steps()).toEqual(["fl-cmd-1-0", "fl-cmd-1-1"]);
    expect(node.querySelector("#fl-cmd-1-1")).toBe(drawn);
  });
});
