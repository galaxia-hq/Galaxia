// A panel in a snapshot (snapshot.ts): the kit's fake, fed the snapshot's home and answered by the page around it --
// what would go over the panel's connection as a snapshot has it, what a panel's kit asks of the page the page's
// host's, a popup the host places, and in a popup's frame its port to its opener.
import { describe, expect, it } from "vitest";
import { snapshotConnect, type SnapshotHost, type SnapshotPopupEvents } from "./snapshot";

const tick = () => new Promise((r) => setTimeout(r, 0));
const HOME = { gatherers: [{ name: "demo", agents: [] }] };

function hostOf(popupName: string | null = null) {
  const calls: { call: string; args: Record<string, unknown> }[] = [];
  const follows: Record<string, (v: unknown) => void> = {};
  const channel = new MessageChannel();
  let events: SnapshotPopupEvents | null = null;
  const host: SnapshotHost & { calls: typeof calls; follows: typeof follows } = {
    calls,
    follows,
    snapshot: { home: HOME },
    popupOf: () => (popupName ? Promise.resolve({ name: popupName, port: channel.port2 }) : null),
    follow: (call, _a, _w, fn) => {
      follows[call] = fn;
      if (call === "ui.mode") fn("whole");
    },
    call: (call, args) => {
      calls.push({ call, args });
      return call === "ui.set_mode" ? args.mode : null;
    },
    popup: (args, _w, e) => {
      events = e;
      calls.push({ call: "ui.popup", args });
      return Promise.resolve({ id: "p1", side: "below", port: channel.port1 });
    },
    closePopup: (id) => {
      calls.push({ call: "closePopup", args: { id } });
      events?.closed("closed");
    },
    sized: () => {},
    pressed: () => {},
    key: (_w, k) => calls.push({ call: "key", args: k }),
  };
  return { host, channel, popupEvents: () => events };
}

describe("a panel in a snapshot", () => {
  it("follows the snapshot's home, finds no apps, and asks the page's own calls of the page's host", async () => {
    const { host } = hostOf();
    const c = snapshotConnect(host, { name: "sidebar", label: "Sidebar" });
    expect(c.popup).toBe(false);
    const g = await c.connect();
    const homes: unknown[] = [];
    g.system.home.watch({ topics: ["gatherers"] }, (item) => homes.push(item));
    await tick();
    expect(homes).toEqual([{ home: HOME, v: 0 }]);
    expect(await g.system.apps.list()).toEqual({ apps: [] });
    await g.system.layout.show("demo", "c1", { view: "files" });
    expect(await g.ui.setMode("compact")).toBe("compact");
    expect(host.calls).toEqual([
      { call: "layout.show", args: { group: "demo", item: "c1", view: "files" } },
      { call: "ui.set_mode", args: { mode: "compact" } },
    ]);
    const modes: unknown[] = [];
    g.ui.mode((m) => modes.push(m));
    await tick();
    host.follows["ui.mode"]("compact");
    expect(modes).toEqual(["whole", "compact"]);
    expect(g.popup).toBeNull();
    // Esc pressed in the frame: the page's
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    expect(host.calls.at(-1)).toMatchObject({ call: "key", args: { key: "Escape" } });
  });

  it("opens a popup the page places: a handle on its port, closed by the panel or the page", async () => {
    const { host, channel } = hostOf();
    const g = await snapshotConnect(host, { name: "sidebar", label: "Sidebar" }).connect();
    const p = await g.ui.popup("card", { anchor: { x: 1, y: 2, w: 0, h: 0 }, place: "below" });
    expect(host.calls.at(-1)).toMatchObject({ call: "ui.popup", args: { name: "card", place: "below" } });
    const got: unknown[] = [];
    channel.port2.onmessage = (ev) => got.push(ev.data);
    p.post({ hello: 1 });
    await new Promise((r) => setTimeout(r, 10));
    expect(got).toEqual([{ hello: 1 }]);
    const why: string[] = [];
    p.onClose((w) => why.push(String(w)));
    p.close();
    expect(why).toEqual(["closed"]);
    expect(p.closed).toBe(true);
  });

  it("in a popup's frame, once the page opens it, its `popup` the page's port to its opener", async () => {
    const { host, channel } = hostOf("menu");
    const c = snapshotConnect(host, { name: "sidebar", label: "Sidebar" });
    expect(c.popup).toBe(true);
    const g = await c.connect();
    expect(g.popup?.name).toBe("menu");
    const got: unknown[] = [];
    g.popup!.onMessage((m) => got.push(m));
    channel.port1.postMessage({ items: [] });
    await new Promise((r) => setTimeout(r, 10));
    expect(got).toEqual([{ items: [] }]);
  });
});
