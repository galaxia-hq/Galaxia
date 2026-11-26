// The panel kit's modes and popups (protocol 1.3; frontend/packages/kit/src/galaxia.js's "Minimized" and "Popups"):
// the panel's mode as the page tells it (ui.mode: what is now first, then each change), what the page's buttons cover
// of its corner, its small form's height and its own ask to page; a popup opened -- its handle on the port the page
// hands the panel, its events, its anchor's hover told -- and a popup's own page, kept ready, connected once opened.
import { describe, expect, it } from "vitest";
import { calls, frame, Ported, tick, type Fn } from "./in-frame";

type Popup = {
  name: string;
  side: string;
  closed: boolean;
  done: Promise<string>;
  post: (m: unknown) => void;
  onMessage: (fn: (m: unknown) => void) => Popup;
  onPlace: (fn: (p: unknown) => void) => Popup;
  onClose: (fn: (why: string) => void) => Popup;
  close: () => void;
};
type G = Record<string, Record<string, Fn>> & { popup: Record<string, Fn> & { name: string }; instance: object };
const corner = () => document.documentElement.style.getPropertyValue("--ag-corner");

describe("a panel's mode (1.3)", () => {
  it("is the page's: whole first, then each change it pushes; its corner as the page says", async () => {
    const f = frame();
    const base = f.answers._hello;
    f.answers._hello = (a) => ({ ...(base(a) as object), mode: "compact", corner: 72 });
    const g = (await f.Galaxia.connect()) as unknown as G;
    const got: unknown[] = [];
    g.ui.mode((m: unknown) => got.push(m));
    await tick();
    expect(got).toEqual(["compact"]);
    expect(corner()).toBe("72px");
    f.push({ push: "mode", value: "whole" });
    f.push({ push: "corner", value: 40 });
    expect(got).toEqual(["compact", "whole"]);
    expect(corner()).toBe("40px");
  });

  it("asks the page for its small form's height, and to be whole or minimized", async () => {
    const f = frame();
    f.answers["ui.compact_height"] = (a) => Math.min(240, Number(a.px));
    f.answers["ui.set_mode"] = (a) => a.mode;
    const g = (await f.Galaxia.connect()) as unknown as G;
    expect(await g.ui.compactHeight(300)).toBe(240);
    expect(calls(f, "ui.compact_height")[0].args).toEqual({ px: 300 });
    expect(await g.ui.setMode("compact")).toBe("compact");
    expect(calls(f, "ui.set_mode")[0].args).toEqual({ mode: "compact" });
  });
});

describe("a popup, from the panel's side (1.3)", () => {
  async function opened(close?: string) {
    const f = frame();
    const g = (await f.Galaxia.connect()) as unknown as G;
    const ch = new MessageChannel();
    f.answers["ui.popup"] = () => new Ported({ id: "p1", side: "below", w: 300, h: 120 }, ch.port1);
    const anchor = { x: 10, y: 20, w: 100, h: 30 };
    const p = (await g.ui.popup("notes", {
      anchor,
      place: "above",
      width: [200, 300],
      ...(close ? { close } : {}),
    })) as Popup;
    return { f, g, p, popupSide: ch.port2, anchor };
  }

  it("asks the page for it, and talks to it over the port the page handed it -- those before a listener, held", async () => {
    const { f, p, popupSide } = await opened();
    expect(calls(f, "ui.popup")[0].args).toEqual({
      name: "notes",
      anchor: { x: 10, y: 20, w: 100, h: 30 },
      place: "above",
      width: [200, 300],
    });
    expect([p.name, p.side, p.closed]).toEqual(["notes", "below", false]);
    const heard: unknown[] = [];
    popupSide.onmessage = (ev) => heard.push(ev.data);
    p.post({ notes: ["milk"] });
    popupSide.postMessage({ picked: 0 });
    popupSide.postMessage({ picked: 1 });
    await until(() => heard.length === 1);
    expect(heard).toEqual([{ notes: ["milk"] }]);
    const back: unknown[] = [];
    p.onMessage((m) => back.push(m));
    await until(() => back.length === 2);
    expect(back).toEqual([{ picked: 0 }, { picked: 1 }]);
    popupSide.close();
  });

  it("is told where it is placed and why it closed, by the page; its close() asks the page", async () => {
    const { f, p } = await opened();
    const placed: unknown[] = [],
      why: string[] = [];
    p.onPlace((v) => placed.push(v)).onClose((w) => why.push(w));
    f.push({ push: "popup", value: { id: "p1", event: "placed", side: "above", w: 280, h: 90 } });
    f.push({ push: "popup", value: { id: "other", event: "closed", why: "esc" } }); // (another's)
    expect(placed).toEqual([{ id: "p1", event: "placed", side: "above", w: 280, h: 90 }]);
    expect(p.side).toBe("above");
    p.close();
    expect(calls(f, "_popup_close")[0].args).toEqual({ id: "p1" });
    f.push({ push: "popup", value: { id: "p1", event: "closed", why: "esc" } });
    expect(why).toEqual(["esc"]);
    expect(p.closed).toBe(true);
    expect(await p.done).toBe("esc");
  });

  it("a hover popup: tells the page whether the pointer is on its anchor, as it moves", async () => {
    const { f } = await opened("hover");
    const said = () => calls(f, "_popup_hover").map((m) => m.args.on);
    expect(said()).toEqual([false]); // (no pointer seen yet)
    f.fire("pointermove", { clientX: 30, clientY: 25 });
    f.fire("pointermove", { clientX: 40, clientY: 30 });
    expect(said()).toEqual([false, true]);
    f.fire("pointermove", { clientX: 300, clientY: 300 });
    f.fire("pointermove", { clientX: 50, clientY: 30 });
    f.fire("mouseout", { relatedTarget: null }); // out of the frame
    expect(said()).toEqual([false, true, false, true, false]);
    expect(calls(f, "_popup_hover")[0].args.id).toBe("p1");
  });

  it("a press is told the page with where it was (a press on the anchor leaves the popup open)", async () => {
    const { f } = await opened();
    f.fire("pointerdown", { clientX: 12, clientY: 22 });
    expect(calls(f, "_pressed").pop()!.args).toEqual({ x: 12, y: 22 });
  });

  it("refuses a close it can't do, before asking", async () => {
    const f = frame();
    const g = (await f.Galaxia.connect()) as unknown as G;
    await expect(g.ui.popup("notes", { close: "never" })).rejects.toThrow(/close "press"/);
    await expect(g.ui.popup("")).rejects.toThrow(/its name/);
    expect(calls(f, "ui.popup")).toHaveLength(0);
  });
});

describe("a popup's own page (1.3)", () => {
  it("connects once the page opens it: bound to its opener's instance, galaxia.popup its own, no connection of its own", async () => {
    const f = frame({ popup: true });
    f.answers._hello = () => ({
      protocol: "1.3",
      popup: true,
      calls: ["ui.theme", "ui.link"],
      theme: { mode: "light", vars: {} },
    });
    let done = false;
    const connected = f.Galaxia.connect().then((g) => {
      done = true;
      return g as unknown as G;
    });
    await tick();
    expect(calls(f, "_hello")[0].args).toEqual({ protocol: expect.any(String), popup: true });
    expect(done).toBe(false); // waiting to be opened
    const ch = new MessageChannel();
    const instance = { app: "notes", label: "Notes", group: "g", id: "i7", title: "Notes", folder: null };
    f.push({ push: "opened", value: { name: "notes", instance, selection: null, theme: { mode: "dark", vars: {} } } }, [
      ch.port2,
    ]);
    const g = await connected;
    expect(g.instance).toEqual(instance);
    expect(g.popup.name).toBe("notes");
    expect(f.url).toBe(""); // no WebSocket opened
    expect((g as unknown as { has: (n: string) => boolean }).has("ui.link")).toBe(true);
    expect((g as unknown as { has: (n: string) => boolean }).has("agents.list")).toBe(false);
    await expect(g.agents.list()).rejects.toMatchObject({ kind: "refused" });
    const heard: unknown[] = [];
    ch.port1.onmessage = (ev) => heard.push(ev.data);
    g.popup.post({ picked: 2 });
    await until(() => heard.length === 1);
    expect(heard).toEqual([{ picked: 2 }]);
    g.popup.close();
    expect(calls(f, "_popup_close")).toHaveLength(1);
    ch.port1.close();
  });
});

async function until(ok: () => boolean) {
  for (let i = 0; i < 100 && !ok(); i++) await new Promise((r) => setTimeout(r, 5));
  expect(ok()).toBe(true);
}

describe("dragging between apps and the page (1.4)", () => {
  it("a drag out of the panel: the page told it starts, each move, and the press let go -> where it went", async () => {
    const f = frame();
    f.answers["ui.drag"] = () => ({ started: true });
    f.answers._drag_end = (a) => (a.cancel ? { dropped: false } : { dropped: true, on: "notes" });
    const g = (await f.Galaxia.connect()) as unknown as G;
    const went = g.ui.drag({ kind: "text", text: "milk", label: "milk" }, 10, 12) as Promise<unknown>;
    await tick();
    expect(calls(f, "ui.drag")[0].args).toEqual({ item: { kind: "text", text: "milk", label: "milk" }, x: 10, y: 12 });
    f.fire("pointermove", { clientX: 400, clientY: -30 }); // (out of the frame: the press keeps its pointer here)
    f.fire("pointerup", { type: "pointerup", clientX: 420, clientY: -40 });
    expect(await went).toEqual({ dropped: true, on: "notes" });
    expect(calls(f, "_drag").map((m) => m.args)).toEqual([{ x: 400, y: -30 }]);
    expect(calls(f, "_drag_end")[0].args).toEqual({ x: 420, y: -40 });
    // given up: Esc
    const again = g.ui.drag({ kind: "text", text: "x" }, 1, 1) as Promise<unknown>;
    await tick();
    f.fire("keydown", { key: "Escape", preventDefault: () => {}, stopPropagation: () => {} });
    expect(await again).toEqual({ dropped: false });
    expect(calls(f, "_drag_end")[1].args).toMatchObject({ cancel: true });
    await expect(g.ui.drag({ text: "no kind" } as never, 0, 0) as Promise<unknown>).rejects.toThrow(/kind/);
  });

  it("takes drops once it registers for them, the page told so; each answered whether it took it", async () => {
    const f = frame();
    const g = (await f.Galaxia.connect()) as unknown as G;
    expect(calls(f, "_drops")).toEqual([]);
    const got: unknown[] = [];
    g.ui.onDrop((item: unknown, x: unknown, y: unknown) => {
      got.push([item, x, y]);
      return (item as { kind: string }).kind === "actor";
    });
    expect(f.posted.filter((m) => m.op === "_drops").map((m) => m.args)).toEqual([{ on: true }]);
    f.tell({ id: 12, call: "drop", args: { item: { kind: "actor", channel: "c1" }, x: 5, y: 6 } });
    f.tell({ id: 14, call: "drop", args: { item: { kind: "file", path: "/a" }, x: 1, y: 2 } });
    await tick();
    expect(got).toEqual([
      [{ kind: "actor", channel: "c1" }, 5, 6],
      [{ kind: "file", path: "/a" }, 1, 2],
    ]);
    expect(f.sent.find((m) => m.reply === 12)).toEqual({ reply: 12, value: true });
    expect(f.sent.find((m) => m.reply === 14)).toEqual({ reply: 14, value: false });
  });
});
