// Chat following its actors itself (watch.ts), through the page's `galaxia` -- a fake's (@galaxia/kit/testing): for
// each actor a pane shows, its view from Chat's backend (`chat/<agent>/watch`, frames) and agents.view, their items kept
// (its view, its record as the home lists it, the harnesses' facts) and the panes drawn again; let go of once no pane shows it, none while the page is not live, followed again a
// second after the platform ends it; and an actor read once, the page paused. And what else Chat reaches the server
// by: a pasted image kept (upload.ts), a call's image shown (side/image.tsx).
import type { FakeGalaxia } from "@galaxia/kit/testing";
import { failure } from "@galaxia/protocol";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { actorOf, backendAnswers, currentOf, fakeGalaxia, harnessInfoOf, sessionOf } from "../core/api/testing";
import { harnessesOf, infoOf, recordOf, recordSeq, useChatData, viewOf } from "./data";
import { harnessName, hasChat, runnableNames } from "./harnesses";
import { setChatHost, type ChatHost } from "./link";
import { imageUrl } from "./side/image";
import type { Actor, ChatView } from "./types";
import { withRecord } from "./provide";
import { upload } from "./upload";
import type { FeedDef } from "./views";
import { AGAIN_MS, follow, followedNow, onDetail, onHarnesses, readOnce, settle } from "./watch";

const A = "g\u0000a",
  B = "g\u0000b";
const view = (n: number): ChatView => ({
  turns: [],
  opening: null,
  current: currentOf({ state: "idle", turn: null }),
  waiting: [],
  taken_back: null,
  version: [n],
});
/** The actor's view as Chat's backend's watch sends it: a frame. */
const pushView = (fake: FakeGalaxia, v: ChatView) => fake.push("stream", { head: { view: v }, data: null });
const HARNESSES = { info: { claude: harnessInfoOf({ label: "Claude Code", runs: true }) }, default: "claude" };

let fake: FakeGalaxia, live: boolean, shown: string[], redrawn: number;

beforeEach(() => {
  fake = fakeGalaxia();
  live = true;
  shown = [];
  redrawn = 0;
  useChatData.setState({ views: new Map(), records: new Map(), harnesses: null, harnessesSeq: 0 });
  setChatHost({
    live: () => live,
    snapshot: false,
    shownActors: () => shown,
    redraw: () => redrawn++,
    pageHarnesses: () => null,
    paneOf: () => null,
  } as unknown as ChatHost);
});
afterEach(() => {
  shown = [];
  settle();
  vi.useRealTimers();
});

/** Each microtask and the fake's answers run. */
const settled = () => new Promise((r) => setTimeout(r, 0));

describe("Chat's own streams", () => {
  it("hands on the agent's detail and the harnesses' facts as they come: one stream for Chat and Details", async () => {
    const details: [string, unknown][] = [],
      facts: unknown[] = [];
    onDetail((actor, d) => details.push([actor, d]));
    onHarnesses((h) => facts.push(h));
    shown = [A];
    follow(A);
    fake.push("agents.view", { detail: { reads: [1] } });
    fake.push("agents.view", { harnesses: { ...HARNESSES, terminals: false } });
    await settled();
    expect(details).toEqual([[A, { reads: [1] }]]);
    expect(facts).toEqual([{ ...HARNESSES, terminals: false }]);
    onDetail(() => {});
    onHarnesses(() => {});
  });

  it("follows each actor shown by agents.view, its view, record and the harnesses' facts kept and drawn", async () => {
    shown = [A];
    follow(A);
    follow(A); // once
    expect(fake.streams("agents.view")).toHaveLength(1);
    expect(fake.stream("agents.view").args).toEqual({
      channel: "a",
      group: "g",
      actor: true,
      detail: true,
      chat: false,
    });
    expect(fake.stream("stream").args).toEqual({ path: "chat/a/watch", query: { group: "g" } });
    const record = actorOf("a", { status: "running", session: sessionOf({ session_id: "a", terminal: true }) });
    pushView(fake, view(1));
    fake.push("agents.view", { actor: record });
    fake.push("agents.view", { harnesses: HARNESSES });
    await settled();
    expect(viewOf(A)?.version).toEqual([1]);
    expect(recordOf(A)).toMatchObject({ channel: "a", status: "running", key: A }); // keyed, as the list keys its own
    expect(harnessesOf()).toEqual({ harness_info: HARNESSES.info, harness_default: "claude" });
    expect(redrawn).toBeGreaterThan(0);
    // what Chat draws: the actor as its stream lists it, else as the page has it
    const page = actorOf("a", { status: "idle" });
    expect(infoOf(A, page).status).toBe("running");
    expect(infoOf(B, page)).toBe(page);
    const seq = recordSeq(A);
    fake.push("agents.view", { actor: null }); // the home lists it no more: the page's stands
    await settled();
    expect(recordSeq(A)).toBeGreaterThan(seq);
    expect(infoOf(A, page)).toBe(page);
  });

  it("draws the pane again when the harnesses' facts come after its view: messageable then", async () => {
    shown = [A];
    follow(A);
    fake.push("agents.view", { actor: actorOf("a", { harness: "claude", cwd: "/w", session: undefined }) });
    pushView(fake, view(1));
    await settled();
    const sig = withRecord({ render: () => null } as unknown as FeedDef).signature!;
    const pane = { g: "g", c: "a" } as unknown as Parameters<typeof sig>[0];
    const before = JSON.stringify(sig(pane));
    expect(hasChat(recordOf(A))).toBe(false); // the facts not here yet: not messageable as drawn
    fake.push("agents.view", { harnesses: HARNESSES }); // the facts after the view, as on a big home
    await settled();
    expect(JSON.stringify(sig(pane))).not.toEqual(before); // the pane drawn again
    expect(hasChat(recordOf(A))).toBe(true); // and it can be messaged
    expect(useChatData.getState().harnessesSeq).toBe(1);
    fake.push("agents.view", { harnesses: HARNESSES }); // the same again: not drawn again for it
    await settled();
    expect(useChatData.getState().harnessesSeq).toBe(1);
  });

  it("reads the harnesses as the stream sent them, else as the page has them", () => {
    expect(harnessName("claude")).toBe("Unknown harness");
    useChatData.setState({ harnesses: { harness_info: HARNESSES.info, harness_default: "claude" } });
    expect(harnessName("claude")).toBe("Claude Code");
    expect(runnableNames("and")).toBe("Claude Code");
    expect(hasChat(actorOf("x", { harness: "claude", cwd: "/w", session: undefined }) as Actor)).toBe(true);
    expect(hasChat(actorOf("x", { harness: "other", cwd: "/w", session: undefined }) as Actor)).toBe(false);
  });

  it("lets go of an actor no pane shows, and follows none while the page is not live", async () => {
    shown = [A, B];
    follow(A);
    follow(B);
    expect(followedNow()).toEqual([A, B]);
    shown = [B];
    follow(B); // the next draw: A's pane gone
    await settled();
    expect(followedNow()).toEqual([B]);
    expect(fake.streams("agents.view")[0].closed).toBe(true);
    live = false; // paused
    follow(B);
    await settled();
    expect(followedNow()).toEqual([]);
    follow(A);
    expect(fake.streams("agents.view")).toHaveLength(2);
  });

  it("lets go of an actor whose item comes once the page is paused, or no pane shows it, and draws nothing of it", async () => {
    shown = [A];
    follow(A);
    live = false; // paused, no draw since
    pushView(fake, view(3));
    await settled();
    expect(viewOf(A)).toBeNull();
    expect(followedNow()).toEqual([]);
    expect(fake.streams("agents.view")[0].closed).toBe(true);
    expect(fake.streams("stream")[0].closed).toBe(true);
    live = true;
    follow(A);
    shown = []; // its pane closed, no draw since
    pushView(fake, view(4));
    await settled();
    expect(viewOf(A)).toBeNull();
    expect(followedNow()).toEqual([]);
  });

  it("follows an actor again a second after the platform ends its stream, not one refused", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout"] });
    shown = [A];
    follow(A);
    fake.stream("agents.view").end(failure("gone", "the platform restarted"));
    await vi.advanceTimersByTimeAsync(AGAIN_MS + 10);
    expect(fake.streams("agents.view")).toHaveLength(2);
    expect(followedNow()).toEqual([A]);
    fake.stream("agents.view").end(failure("refused", "no such agent"));
    await vi.advanceTimersByTimeAsync(AGAIN_MS * 3);
    expect(fake.streams("agents.view")).toHaveLength(2);
    expect(followedNow()).toEqual([]);
  });

  it("reads an actor once, the page paused, till its view and record came", async () => {
    live = false;
    backendAnswers(fake, { view: () => view(7) });
    fake.onStream("agents.view", (s) => s.push({ actor: actorOf("a", { status: "idle" }) }));
    await readOnce(A);
    expect(viewOf(A)?.version).toEqual([7]);
    expect(recordOf(A)?.status).toBe("idle");
    expect(fake.streams("agents.view")[0].closed).toBe(true);
  });
});

describe("what else Chat reaches the server by", () => {
  it("keeps a pasted file for the agent by agents.upload, its bytes as they are", async () => {
    fake.answers["agents.upload"] = { path: "/home/u/.galaxia/uploads/x.png" };
    const f = new File([new Uint8Array([137, 80, 78, 71])], "shot.png", { type: "image/png" });
    expect(await upload(f)).toBe("/home/u/.galaxia/uploads/x.png");
    const [made] = fake.made("agents.upload");
    expect([made.type, made.name, [...(made.data as Uint8Array)]]).toEqual([
      "image/png",
      "shot.png",
      [137, 80, 78, 71],
    ]);
  });

  it("shows a call's image from agents.image's bytes, fetched once", async () => {
    const made: Blob[] = [];
    vi.stubGlobal("URL", { ...URL, createObjectURL: (b: Blob) => (made.push(b), `blob:${made.length}`) });
    fake.answers["agents.image"] = { type: "image/png", data: new Uint8Array([1, 2, 3]) };
    const url = await imageUrl("g", 12, "call-1");
    expect(url).toBe("blob:1");
    expect(await imageUrl("g", 12, "call-1")).toBe(url);
    expect(fake.made("agents.image")).toEqual([{ row: 12, call: "call-1", group: "g" }]);
    expect(made[0].type).toBe("image/png");
    vi.unstubAllGlobals();
  });
});
