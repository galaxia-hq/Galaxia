// A user's message in its bubble: a `!` command and its output, a command typed as /name; a message not the user's -- one
// between actors, a watch's news, an app's own message, one the actor sent -- drawn as an agent's thought is (its row).
import { act } from "@testing-library/react";
import { afterEach, beforeAll, beforeEach, describe, expect, it } from "vitest";
import { actorOf, gathererOf, homeOf, sentMessageOf, userMessageOf } from "../core/api/testing";
import { loadVendored } from "@galaxia/ui/testing";
import { ACTOR, AT, showEveryKind, testPage, turn } from "./testing";
import type { Actor } from "./types";

const HELPER: Actor = actorOf("abc12345-6789", { avatar: "animal/owl", name: { text: "Fixer", by: "user" } });
const COORDINATOR: Actor = actorOf("zz-1", { role: "coordinator", avatar: "animal/koala" });

beforeAll(() => loadVendored());
beforeEach(() => showEveryKind());
afterEach(() => document.body.replaceChildren());

/** The page with one turn whose message is `text`, the actors of its gatherer `agents`. */
function drawn(text: string, over: Parameters<typeof turn>[1] = {}, agents: Actor[] = [ACTOR]) {
  const t = page(text, over, agents);
  return { ...t, node: t.page.draw() };
}
function page(text: string, over: Parameters<typeof turn>[1], agents: Actor[]) {
  return testPage([turn(0, { text, ...over })], {
    home: homeOf({ now: AT, gatherers: [gathererOf("g", { agents })] }),
  });
}

describe("Bubble", () => {
  it("draws a `!` command in a bash bubble, what it printed under it", () => {
    const { node } = drawn("! echo hi", { kind: "user_command", output: "hi\n" });
    const bash = node.querySelector(".fl-head > .fl-bash")!;
    expect(bash.firstElementChild!.className).toBe("fl-user bash");
    const words = bash.querySelector(".tx.bang")!;
    expect(words.querySelector(".bash-mark")!.textContent).toBe("!");
    expect(words.querySelector(".sh-t")!.textContent).toBe("echo hi");
    expect(bash.querySelector("pre.fl-bash-out")!.textContent).toBe("hi\n");
    expect(drawn("!true", { output: "" }).node.querySelector("pre.fl-bash-out.none")!.textContent).toBe("no output");
    // not run yet: the bubble alone
    expect(drawn("! ls").node.querySelector(".fl-bash")).toBeNull();
  });

  it("draws a command typed as /name in the terminal's type, any other message as written", () => {
    expect(drawn("/greet Bob", { kind: "user_command" }).node.querySelector(".fl-user > .tx")!.className).toBe(
      "tx bang",
    );
    const plain = drawn("<b>hi</b>").node.querySelector(".fl-user > .tx")!;
    expect(plain.className).toBe("tx");
    expect(plain.textContent).toBe("<b>hi</b>");
  });

  it("draws a message from the gatherer agent as an agent's message: 'Actor message', its first line; opened, from whom to whom", () => {
    const text = "Message from the gatherer agent:\n\nRun the tests.\nThen report.";
    const t = page(
      text,
      { sender: { from: "coordinator", id: null, name: null, text: "Run the tests.\nThen report." } },
      [ACTOR, COORDINATOR],
    );
    const node = t.page.draw();
    expect(node.querySelector(".fl-crew")).toBeNull(); // (no band)
    const bubble = node.querySelector(".fl-head > .fl-user")!;
    expect(bubble.className).toBe("fl-user crew msg");
    const msg = bubble.querySelector<HTMLDetailsElement>("details.fl-reply.actor-msg")!;
    expect(msg.open).toBe(false);
    expect(msg.querySelector("summary .lbl")!.textContent).toBe("Actor message:");
    expect(msg.querySelector("summary .first")!.textContent).toBe("Run the tests.");
    expect(msg.querySelector(".msg-route")!.textContent).toBe("From Coordinator agent to this actor");
    expect(msg.querySelector(".md")!.textContent).toContain("Then report.");
  });

  it("names a message from another actor by the actor, and draws a watch's news as one: a notice's row", () => {
    const text = "Message from actor abc12345-6789:\n\nDone with the parser.";
    const t = page(
      text,
      { sender: { from: "actor", id: "abc12345-6789", name: null, text: "Done with the parser." } },
      [ACTOR, HELPER],
    );
    const news = "Update (watch 3): actor abc12345-6789 is done: its turn is over.";
    const told = { from: "update", id: "abc12345-6789", name: null, how: "its turn is over", watch: 3, text: "" };
    t.page.feed.data!.turns.push(turn(1, { text: news, sender: told }));
    t.page.feed.data!.turn = 1;
    const node = t.page.draw();
    const from = node.querySelector("#fl-turn-0 .fl-user.crew.msg")!;
    expect(from.querySelector(".msg-route")!.textContent).toBe("From Fixer to this actor");
    // the news: an actor message's row, a notice's -- which actor is done, and how; opened, from the watch
    const quiet = node.querySelector("#fl-turn-1 .fl-head > .fl-user")!;
    expect(quiet.className).toBe("fl-user crew msg update");
    const row = quiet.querySelector<HTMLDetailsElement>("details.fl-reply.actor-msg.notice")!;
    expect(row.open).toBe(false);
    expect(row.querySelector("summary .lbl")!.textContent).toBe("Notice:");
    expect(row.querySelector("summary .first")!.textContent).toBe("Fixer is done · its turn is over");
    expect(row.querySelector(".msg-route")!.textContent).toBe("From Galaxia (watch 3) to this actor");
    expect(row.querySelector(".said")!.textContent).toBe("Fixer is done: its turn is over.");
    expect(node.querySelector(".fl-crew, .crew-more")).toBeNull(); // (no band, no toggle of its own)
  });

  it("knows a message from another actor by who the view says it is from, never by its words", () => {
    const text = "Message from actor abc12345-6789:\n\nDone with the parser."; // (the user's, typed so: no sender)
    const node = drawn(text, {}, [ACTOR, HELPER]).node;
    expect(node.querySelector(".fl-crew")).toBeNull();
    expect(node.querySelector(".fl-user")!.className).toBe("fl-user");
    expect(node.querySelector(".fl-user > .tx")!.textContent).toBe(text);
  });

  it("(1.10) draws an app's own message as an actor message's row: 'Notice:', its kind's line, its fields as text", () => {
    const note =
      '(From the executor: background command) Background command "make" completed (exit code 0, after 3 s; ' +
      "executor command executor-1): read its output to see what it printed.";
    const sender = {
      from: "app",
      id: "executor",
      name: null,
      kind: "command_ended",
      fields: { how: "Finished", command: "<b>make</b> **all**", result: "exit 0 after 3 s" },
      text: note,
    };
    const t = page(note, { sender }, [ACTOR]);
    const node = t.page.draw();
    expect(node.querySelector(".fl-crew, .crew-more")).toBeNull(); // (no band, no toggle of its own)
    const bubble = node.querySelector(".fl-head > .fl-user")!;
    expect(bubble.className).toBe("fl-user crew msg notice");
    const row = bubble.querySelector<HTMLDetailsElement>("details.fl-reply.actor-msg.notice")!;
    expect(row.querySelector("summary .dot")!.textContent).toBe("■"); // the notices' square
    expect(row.querySelector("summary .lbl")!.textContent).toBe("Notice:");
    const first = row.querySelector("summary .first")!;
    expect(first.textContent).toBe("Finished: <b>make</b> **all** · exit 0 after 3 s");
    expect(first.children).toHaveLength(0); // a field is text, never markup
    expect(row.open).toBe(false);
    act(() => row.querySelector<HTMLElement>("summary")!.click());
    expect(row.open).toBe(true);
    expect(row.querySelector(".msg-route")!.textContent).toBe("From Executor to this actor");
    expect(row.querySelector(".said")!.textContent).toBe(note); // the words the agent was given, as they were
    expect(row.querySelector(".md")).toBeNull(); // (an app's words never markdown)
  });

  it("(1.10) draws an app's message of no kind it declares by its words' first line, past who it is from", () => {
    const note = "(From the executor: background command) Background command ended.\nMore.";
    const sender = { from: "app", id: "executor", name: null, kind: "other", fields: {}, text: note };
    const node = drawn(note, { sender }).node;
    expect(node.querySelector(".actor-msg.notice summary .first")!.textContent).toBe("Background command ended.");
  });

  it("draws another agent's words in markdown, and an earlier turn's message no button: its summary alone opens it", () => {
    const text = "Message from the gatherer agent:\n\nRun **the** tests.";
    const sender = { from: "coordinator", id: null, name: null, text: "Run **the** tests." };
    const t = page(text, { sender }, [ACTOR, COORDINATOR]);
    t.page.feed.data!.turns.push(turn(1, { text: "next" }));
    t.page.feed.data!.turn = 1;
    const node = t.page.draw();
    const head = node.querySelector("#fl-turn-0 .fl-head .fl-user.crew")!;
    expect(head.tagName).toBe("DIV"); // (a button holds no link)
    expect(head.getAttribute("role")).toBeNull(); // (never a user's turn head: nothing of the turn's to click)
    expect(head.querySelector(".actor-msg .md strong")!.textContent).toBe("the");
    expect(head.querySelector("summary .first")!.textContent).toBe("Run the tests."); // (its marks taken off)
  });

  it("draws a message an app wrote with its block as the app draws it", () => {
    const words = drawn("[app] Click the button").node.querySelector(".fl-user > .tx")!;
    expect(words.outerHTML).toBe('<span class="tx">Click the button</span>');
  });

  it("names a coordinator agent after its folder: its own name, else the folder its message says it is over", () => {
    const text =
      'Message from the coordinator agent over "paper/Figures" (answer it with: galaxia actors send ff-1 "..."):\n\nWait.';
    const named: Actor = actorOf("ff-1", {
      role: "coordinator",
      over: "folder:3",
      avatar: null,
      name: { text: "Figures coordinator", by: "platform" },
    });
    const sender = { from: "coordinator", id: "ff-1", name: null, over: "paper/Figures", text: "Wait." };
    const said = (agents: Actor[]) =>
      page(text, { sender }, agents).page.draw().querySelector(".fl-user .msg-route b")!.textContent;
    expect(said([ACTOR, named])).toBe("Figures coordinator");
    expect(said([ACTOR])).toBe("Figures coordinator"); // not listed here: by its folder
    const sent = [sentMessageOf("Please settle it.", { kind: "send", to: "ff-1", to_name: "Figures coordinator" })];
    const node = drawn("Ask", { sent }, [ACTOR, named]).node;
    expect(node.querySelector("#fl-turn-0 > .actor-msg .msg-route")!.textContent).toBe(
      "From this actor to Figures coordinator",
    );
  });

  it("draws what the actor sent another as an actor message, from it to its receiver", () => {
    const sent = [
      sentMessageOf("Please review.", { kind: "send", to: "abc12345-6789" }),
      sentMessageOf("Coordinate.", { kind: "send", to: "x", to_name: "Coordinator agent" }),
      sentMessageOf("Start here.", { kind: "new", to: "ffff0000-1" }),
    ];
    const node = drawn("Ask", { sent }, [ACTOR, HELPER, COORDINATOR]).node;
    const msgs = [...node.querySelectorAll("#fl-turn-0 > details.actor-msg")];
    expect(msgs.map((b) => b.querySelector(".msg-route")!.textContent)).toEqual([
      "From this actor to Fixer",
      "From this actor to the coordinator agent",
      "From this actor to actor ffff0000 (a new actor, started with it)",
    ]);
    expect(msgs.map((b) => b.querySelector("summary")!.getAttribute("title"))).toEqual([
      "Sent with `galaxia actors send`",
      "Sent with `galaxia actors send`",
      "A new actor, started with this message",
    ]);
    expect(msgs[0].querySelector("summary .first")!.textContent).toBe("Please review.");
  });

  it("draws a message written mid-turn as any message, stacked on none (a view of before that still has one)", () => {
    const text = "Message from the gatherer agent:\n\nAlso this.";
    const sender = { from: "coordinator", id: null, name: null, text: "Also this." };
    const t = page("Ask", { more: [userMessageOf(text, { kind: "mid_turn", sender }), userMessageOf("And this")] }, [
      ACTOR,
    ]);
    const node = t.page.draw();
    expect(node.querySelector(".joined")).toBeNull();
    expect([...node.querySelectorAll("#fl-turn-0 > .fl-user")].map((b) => b.className)).toEqual([
      "fl-user crew msg",
      "fl-user",
    ]);
  });
});
