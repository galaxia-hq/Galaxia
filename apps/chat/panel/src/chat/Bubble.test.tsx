// A user's message in its bubble: a `!` command and its output, a command typed as /name, a message between actors in
// its band (folded to its first lines, its toggle), a watch's news, an app's own message, a message the actor sent.
import { act } from "@testing-library/react";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { actorOf, gathererOf, homeOf, sentMessageOf, userMessageOf } from "../core/api/testing";
import { loadVendored } from "@galaxia/ui/testing";
import { ACTOR, AT, testPage, turn } from "./testing";
import type { Actor } from "./types";

const HELPER: Actor = actorOf("abc12345-6789", { avatar: "animal/owl", name: { text: "Fixer", by: "user" } });
const COORDINATOR: Actor = actorOf("zz-1", { role: "coordinator", avatar: "animal/koala" });

beforeAll(() => loadVendored());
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

  it("draws a message from the gatherer agent in its band, with its face and name, folded to its lines", () => {
    const text = "Message from the gatherer agent:\n\nRun the tests.";
    const t = page(text, { sender: { from: "coordinator", id: null, name: null, text: "Run the tests." } }, [
      ACTOR,
      COORDINATOR,
    ]);
    const node = t.page.draw();
    const band = node.querySelector(".fl-head > .fl-crew")!;
    expect(band.className).toBe("fl-crew crew-fold");
    const bubble = band.querySelector(":scope > .fl-user")!;
    expect(bubble.className).toBe("fl-user crew");
    expect(bubble.querySelector(".crew-face")!.getAttribute("src")).toBe("/avatars/animal/koala.svg?frame=hexagon");
    expect(bubble.querySelector(".crew-from")!.textContent).toBe("Coordinator agent");
    expect(bubble.querySelector(".crew-text")!.textContent!.trim()).toBe("Run the tests."); // (in markdown)
    const more = band.querySelector<HTMLButtonElement>(":scope > .crew-more")!;
    expect(more.textContent).toBe("Show all");
    act(() => more.click());
    expect(band.className).toBe("fl-crew crew-fold long open");
    expect(more.textContent).toBe("Show less");
    expect(more.getAttribute("aria-expanded")).toBe("true");
    // kept so across draws
    t.page.draw();
    expect(node.querySelector(".fl-crew")!.className).toBe("fl-crew crew-fold long open");
  });

  it("names a message from another actor by the actor, and a watch's news quietly", () => {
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
    const from = node.querySelector("#fl-turn-0 .fl-crew .fl-user")!;
    expect(from.querySelector(".crew-from")!.textContent).toBe("Fixer");
    expect(from.querySelector(".crew-face")!.getAttribute("src")).toBe("/avatars/animal/owl.svg");
    // news with no words after: no band, a quiet bubble
    const quiet = node.querySelector("#fl-turn-1 .fl-head > .fl-user")!;
    expect(quiet.className).toBe("fl-user crew update");
    expect(quiet.querySelector(".crew-from")!.textContent).toBe("Fixer is done · its turn is over");
    expect(quiet.querySelector(".crew-text")).toBeNull();
  });

  it("knows a message from another actor by who the view says it is from, never by its words", () => {
    const text = "Message from actor abc12345-6789:\n\nDone with the parser."; // (the user's, typed so: no sender)
    const node = drawn(text, {}, [ACTOR, HELPER]).node;
    expect(node.querySelector(".fl-crew")).toBeNull();
    expect(node.querySelector(".fl-user")!.className).toBe("fl-user");
    expect(node.querySelector(".fl-user > .tx")!.textContent).toBe(text);
  });

  it("(1.10) draws an app's own message as a notice: its kind's line, its fields as plain text, its words folded", () => {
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
    const band = node.querySelector(".fl-head > .fl-crew")!;
    expect(band.classList.contains("notice")).toBe(true);
    const bubble = band.querySelector(":scope > .fl-user")!;
    expect(bubble.className).toBe("fl-user crew notice");
    const line = bubble.querySelector(".notice-line")!;
    expect(line.textContent).toBe("Executor · Finished: <b>make</b> **all** · exit 0 after 3 s");
    expect(line.querySelector("b, strong")).toBeNull(); // a field is text, never markup
    const more = band.querySelector<HTMLButtonElement>(":scope > .crew-more")!;
    expect(more.textContent).toBe("Show the message");
    expect(band.classList.contains("open")).toBe(false);
    act(() => more.click());
    expect(more.textContent).toBe("Hide the message");
    expect(bubble.querySelector(".crew-text")!.textContent).toBe(note);
  });

  it("(1.10) draws an app's message of no kind it declares by its words' first line, past who it is from", () => {
    const note = "(From the executor: background command) Background command ended.\nMore.";
    const sender = { from: "app", id: "executor", name: null, kind: "other", fields: {}, text: note };
    const node = drawn(note, { sender }).node;
    expect(node.querySelector(".notice-line")!.textContent).toBe("Executor · Background command ended.");
  });

  it("draws another agent's words in markdown, as an agent's reply is, and an earlier turn's in a box clicks fold", () => {
    const text = "Message from the gatherer agent:\n\nRun **the** tests.";
    const sender = { from: "coordinator", id: null, name: null, text: "Run **the** tests." };
    const t = page(text, { sender }, [ACTOR, COORDINATOR]);
    t.page.feed.data!.turns.push(turn(1, { text: "next" }));
    t.page.feed.data!.turn = 1;
    const node = t.page.draw();
    const head = node.querySelector("#fl-turn-0 .fl-head .fl-user.crew")!;
    expect(head.tagName).toBe("DIV"); // (a button holds no link)
    expect(head.getAttribute("role")).toBe("button");
    expect(head.querySelector(".crew-md strong")!.textContent).toBe("the");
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
      page(text, { sender }, agents).page.draw().querySelector(".fl-user .crew-from")!.textContent;
    expect(said([ACTOR, named])).toBe("Figures coordinator");
    expect(said([ACTOR])).toBe("Figures coordinator"); // not listed here: by its folder
    const sent = [sentMessageOf("Please settle it.", { kind: "send", to: "ff-1", to_name: "Figures coordinator" })];
    const node = drawn("Ask", { sent }, [ACTOR, named]).node;
    expect(node.querySelector("#fl-turn-0 > .fl-sent .crew-from")!.textContent).toBe("To Figures coordinator");
  });

  it("draws what the actor sent another, with its receiver's face and name", () => {
    const sent = [
      sentMessageOf("Please review.", { kind: "send", to: "abc12345-6789" }),
      sentMessageOf("Coordinate.", { kind: "send", to: "x", to_name: "Coordinator agent" }),
      sentMessageOf("Start here.", { kind: "new", to: "ffff0000-1" }),
    ];
    const node = drawn("Ask", { sent }, [ACTOR, HELPER, COORDINATOR]).node;
    const bubbles = [...node.querySelectorAll("#fl-turn-0 > .fl-sent")];
    expect(bubbles.map((b) => b.querySelector(".crew-from")!.textContent)).toEqual([
      "To Fixer",
      "To the coordinator agent",
      "Started actor ffff0000",
    ]);
    expect(bubbles.map((b) => b.getAttribute("title"))).toEqual([
      "Sent with `galaxia actors send`",
      "Sent with `galaxia actors send`",
      "A new actor, started with this message",
    ]);
    expect(bubbles[0].className).toBe("fl-sent crew crew-fold");
    expect(bubbles[1].querySelector(".crew-face")!.getAttribute("src")).toBe("/avatars/animal/koala.svg?frame=hexagon");
    expect(bubbles[0].querySelector(".crew-body > .crew-more")!.textContent).toBe("Show all");
  });

  it("puts a message written mid-turn between actors in a band stacked on the turn's message", () => {
    const text = "Message from the gatherer agent:\n\nAlso this.";
    const sender = { from: "coordinator", id: null, name: null, text: "Also this." };
    const t = page("Ask", { more: [userMessageOf(text, { kind: "mid_turn", sender })] }, [ACTOR]);
    const band = t.page.draw().querySelector("#fl-turn-0 > .fl-crew")!;
    expect(band.className).toBe("fl-crew joined crew-fold");
    expect(band.firstElementChild!.className).toBe("fl-user crew");
  });
});
