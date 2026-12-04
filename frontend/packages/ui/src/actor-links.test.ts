// Links to actors in a message drawn (actor-links.ts): an agent's `[words](ag://actors/<id>)`, and an actor's id named
// bare, each drawn with the actor's avatar and its name on hover -- a link whose words are its id named instead -- and
// drawn again as the actors change.
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { actorNamed, actorsVersion, linkActors, onActors, setActors, type KnownActor } from "./actor-links";
import { markdown, replyBlocksFrom } from "./md";
import { HARNESS_INFO, loadVendored } from "./testing";

const PARSER = "8a8c9673-3755-42ff-97b1-2a00e2882cfe",
  SPAWN = "019a1f2b-3c4d-7e5f-8a9b-0c1d2e3f4a5b",
  TWIN = "019a1f2b-ffff-7e5f-8a9b-0c1d2e3f4a5b";
let actors: KnownActor[] = [];
const be = (list: KnownActor[]) => {
  actors = list;
  setActors(() => actors);
};

beforeAll(() => {
  loadVendored();
  replyBlocksFrom(() => HARNESS_INFO);
});
afterEach(() => be([]));

describe("an actor named by a link or its id", () => {
  it("is the one whose id it is, else the one alone whose id starts with it (8 characters at least)", () => {
    be([
      { channel: PARSER, name: "Parser fixes" },
      { channel: SPAWN, name: "Spawn one" },
      { channel: TWIN, name: "Its twin" },
    ]);
    expect(actorNamed(PARSER)?.name).toBe("Parser fixes");
    expect(actorNamed("8A8C9673")?.name).toBe("Parser fixes");
    expect(actorNamed("8a8c967")).toBeNull(); // too short
    expect(actorNamed("019a1f2b")).toBeNull(); // two start so
    expect(actorNamed("019a1f2b-3c4d")?.name).toBe("Spawn one");
    expect(actorNamed("deadbeef")).toBeNull();
  });
});

describe("a link to an actor", () => {
  const link = (md: string) => markdown(md).querySelector("a")!;

  it("is kept for the page to open, its avatar before its words and its name, group and status on hover", () => {
    be([{ channel: PARSER, name: "Parser fixes", avatar: "hamster", group: "making_ag", status: "Running" }]);
    const a = link(`Ask [the parser's actor](ag://actors/${PARSER}).`);
    expect(a.getAttribute("href")).toBe(`ag://actors/${PARSER}`);
    expect(a.classList.contains("ag-link")).toBe(true);
    expect(a.classList.contains("ag-actor")).toBe(true);
    expect(a.dataset.actor).toBe(PARSER);
    expect(a.hasAttribute("target")).toBe(false);
    expect(a.style.getPropertyValue("--ag-mark")).toBe('url("/avatars/hamster.svg")');
    expect(a.title).toBe("Parser fixes · in making_ag · Running");
    expect(a.textContent).toBe("the parser's actor"); // its words, as written
  });

  it("whose words are only the actor's id shows its name instead, and its words again once it is no actor here", () => {
    be([{ channel: PARSER, name: "Parser fixes", avatar: "hamster" }]);
    const box = markdown(`Done by [8a8c9673](ag://actors/8a8c9673).`);
    const a = box.querySelector("a")!;
    expect(a.textContent).toBe("Parser fixes");
    be([]);
    linkActors(box);
    expect(a.textContent).toBe("8a8c9673");
    expect(a.classList.contains("ag-unknown")).toBe(true);
    expect(a.title).toBe("No actor 8a8c9673 here");
  });

  it("to a coordinator agent draws its avatar in its hexagon, as every view does", () => {
    be([
      { channel: PARSER, name: "Coordinator agent", avatar: "owl", role: "coordinator" },
      { channel: SPAWN, name: "Spawn one", avatar: "hamster", role: null },
    ]);
    const [lead, other] = [
      ...markdown(`[it](ag://actors/${PARSER}) and [the other](ag://actors/${SPAWN})`).querySelectorAll("a"),
    ];
    expect(lead.style.getPropertyValue("--ag-mark")).toBe('url("/avatars/owl.svg?frame=hexagon")');
    expect(other.style.getPropertyValue("--ag-mark")).toBe('url("/avatars/hamster.svg")');
  });

  it("to no actor known keeps its words, marked as such, with no avatar", () => {
    const a = link("[someone](ag://actors/deadbeef00)");
    expect(a.classList.contains("ag-actor")).toBe(true);
    expect(a.classList.contains("ag-unknown")).toBe(true);
    expect(a.classList.contains("ag-no-mark")).toBe(true);
    expect(a.textContent).toBe("someone");
  });
});

describe("an actor's id named bare", () => {
  it("is a link to it, its words as written, where it names one actor known", () => {
    be([{ channel: PARSER, name: "Parser fixes", avatar: "hamster" }]);
    const box = markdown(`Tell actor 8a8c9673 and \`${PARSER}\`; not 2b8bba82, nor x8a8c9673, nor 8a8c9673x.`);
    const links = [...box.querySelectorAll("a")];
    expect(links.map((a) => [a.textContent, a.getAttribute("href")])).toEqual([
      ["8a8c9673", "ag://actors/8a8c9673"],
      [PARSER, `ag://actors/${PARSER}`],
    ]);
    expect(links[0].title).toBe("Parser fixes");
    expect(links[1].parentElement?.tagName).toBe("CODE"); // in inline code too
    expect(box.textContent?.trim()).toBe(
      `Tell actor 8a8c9673 and ${PARSER}; not 2b8bba82, nor x8a8c9673, nor 8a8c9673x.`,
    );
  });

  it("is left as words in a block of code, and in a link already", () => {
    be([{ channel: PARSER, name: "Parser fixes" }]);
    const box = markdown("```\ngalaxia actors send 8a8c9673 hi\n```\n\n[see 8a8c9673](https://example.org/8a8c9673)");
    expect(box.querySelectorAll("a.ag-actor")).toHaveLength(0);
  });

  it("is made a link once the actor is known, as the actors change", () => {
    const box = markdown("Ask 8a8c9673.");
    expect(box.querySelector("a")).toBeNull();
    let told = 0;
    const stop = onActors(() => told++);
    const was = actorsVersion();
    be([{ channel: PARSER, name: "Parser fixes" }]);
    stop();
    expect(told).toBe(1);
    expect(actorsVersion()).toBe(was + 1);
    linkActors(box);
    linkActors(box); // (again: the same one link)
    expect(box.querySelectorAll("a.ag-actor")).toHaveLength(1);
  });
});
