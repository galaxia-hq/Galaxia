// The Launcher's page (Launcher.tsx, actions.ts, where.ts) on a fake Galaxia (@galaxia/kit/testing's FakeGalaxia: the
// Launcher's own manifest, first party): drawn from the home it follows and the new tab the page tells it; Enter starts
// an actor where its line says -- filed, shown in the tab, sent what was typed -- or says why not; an app opened in the
// tab, or started with its agent; where the next new tab starts.
import { listFrom } from "@galaxia/ui/home/list";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { failure } from "@galaxia/protocol";
import { FakeGalaxia } from "@galaxia/kit/testing";
import type { PanelGalaxia } from "./galaxia";
import { Launcher } from "./Launcher";
import { start } from "./start";
import { NO_TAB, useLauncher } from "./store";

const CAPABILITIES = {
  home: true,
  organize: true,
  chat: true,
  layout: true,
  notifications: true,
};
const NEW = "a1012e00-0000-4000-8000-0000000000e1";

const actor = (channel: string, cwd: string, last: number, more: Record<string, unknown> = {}) => ({
  channel,
  cwd,
  last,
  status: "idle",
  ...more,
});
/** A home: groups demo and side, the list's folder "fixes" (what starts in it: demo's), both harnesses running, Claude
 * Code's mark none. */
function home(over: Record<string, unknown> = {}) {
  return {
    gatherers: [
      { name: "demo", last: 5, agents: [actor("a", "/h/demo", 5)] },
      { name: "side", last: 9, agents: [actor("c", "/h/side", 9)] },
    ],
    ...listFrom({ tree: { folders: [{ id: 7, parent: null, name: "fixes", group: "demo" }], filed: {} } }),
    merged: false,
    cwd: "/h",
    home_dir: "/h",
    harnesses: ["claude", "codex"],
    harness_info: {
      claude: { runs: true, mcp: true, label: "Claude Code" },
      codex: { runs: true, mcp: true, label: "Codex" },
    },
    instances: {},
    ...over,
  };
}
const APPS = {
  apps: [
    { name: "notepad", label: "Notepad", description: "notes" },
    {
      name: "docwriter",
      label: "DocWriter",
      agent: { offered: true },
      opens_with_agent: true,
    },
    { name: "browser", label: "Browser", agent: { offered: true }, opens_with_agent: true },
    { name: "chat", label: "Chat", first_party: true },
  ],
};

let fake: FakeGalaxia, stop: () => void;
/** This browser's start pick, as the page keeps it (layout.set_start) and gives it (layout.new_tab's `start`). */
let pick: { place: unknown; harness: unknown };
const order = () =>
  fake.calls.map((c) => c.call).filter((c) => !["home.watch", "layout.new_tab", "apps.list"].includes(c));
const box = () =>
  screen.getByRole("textbox", {
    name: "Message a new actor",
  }) as HTMLTextAreaElement;
const chip = (which: string) => document.querySelector(`.nt-chip[data-pop="nt:${which}"] .val`)?.textContent;
const tab = (over: Record<string, unknown> = {}) =>
  act(() =>
    fake.push("layout.new_tab", {
      tab: "t1",
      draft: "",
      focus: 1,
      selected: { group: "demo", channel: "a" },
      desktop: false,
      start: pick,
      ...over,
    }),
  );
const homeIs = (h: Record<string, unknown>) => act(() => fake.push("home.watch", { home: h, v: 1 }));
const enter = () => act(async () => void fireEvent.keyDown(box(), { key: "Enter" }));

beforeEach(() => {
  localStorage.clear();
  pick = { place: null, harness: null };
  useLauncher.setState({
    home: null,
    apps: [],
    tab: NO_TAB,
    text: "",
    place: null,
    cwd: null,
    harness: null,
    machine: null,
    suggested: null,
  });
  useLauncher.setState({ error: "", busy: "" });
  vi.stubGlobal("requestAnimationFrame", (fn: () => void) => setTimeout(fn, 0));
  fake = new FakeGalaxia({
    manifest: {
      name: "launcher",
      label: "Launcher",
      capabilities: CAPABILITIES,
    },
    firstParty: true,
    instance: { app: "launcher", group: "demo", id: "l1" },
    answers: {
      "apps.list": APPS,
      "agents.create": (a: Record<string, unknown>) => ({
        session_id: NEW,
        gatherer: a.alone ? `self:${NEW}` : a.group,
      }),
      "agents.send": (a: Record<string, unknown>) => ({
        channel: a.channel,
        queued: false,
        terminal: false,
      }),
      "tree.move": { folders: {} },
      "layout.set_start": (a: Record<string, unknown>) => void (pick = { ...pick, ...a }),
      "apps.open": { id: "i9", app: "notepad", gatherer: "demo" },
      "apps.start": {
        instance: { id: "i8" },
        session: { session_id: "s8", gatherer: "demo" },
      },
    },
  });
  render(<Launcher />);
  stop = start(fake.galaxia as unknown as PanelGalaxia);
});
afterEach(() => {
  stop();
  cleanup();
  vi.unstubAllGlobals();
});

describe("a new tab's page", () => {
  it.each(["paste", "drop"])("attaches an image on %s before it can send the first message", async (method) => {
    homeIs(home());
    tab({ draft: "Look at this" });
    let finish!: (value: { path: string }) => void;
    fake.answers["agents.upload"] = () => new Promise((resolve) => (finish = resolve));
    const file = new File([new Uint8Array([137, 80, 78, 71])], "shot.png", { type: "image/png" });
    box().setSelectionRange(box().value.length, box().value.length);
    await act(async () => {
      if (method === "paste") fireEvent.paste(box(), { clipboardData: { files: [file] } });
      else fireEvent.drop(box(), { dataTransfer: { types: ["Files"], files: [file] } });
    });
    await vi.waitFor(() => expect(fake.made("agents.upload")).toHaveLength(1));
    expect(fake.made("agents.upload")[0]).toMatchObject({ type: "image/png", name: "shot.png", draft: "t1" });
    await enter();
    expect(fake.made("agents.create")).toHaveLength(0);

    const path = "/home/u/.galaxia/uploads/shot.png";
    await act(async () => finish({ path }));
    expect(fake.made("layout.set_draft")).toEqual([
      { text: `Look at this [Image: ${path}] `, tab: "t1", previous: "Look at this" },
    ]);
    expect(box().value).toBe(`Look at this [Image: ${path}] `);
    await enter();
    expect(fake.made("agents.stage_images")).toHaveLength(0);
    expect(fake.made("agents.send")).toEqual([{ channel: NEW, text: `Look at this [Image: ${path}]`, group: "demo" }]);
  });

  it("retains the draft on failed remote delivery and stages it on the newly selected Galaxia", async () => {
    homeIs(home());
    const source = "Look [Image: /origin/uploads/draft-t1-shot.png] ";
    const destination = "Look [Image: /second/uploads/peer-shot.png]";
    tab({ draft: source });
    act(() => useLauncher.setState({ machine: "galaxia:first", cwd: "/first/work" }));
    fake.answers["agents.stage_images"] = () => {
      throw failure("unavailable", "the first Galaxia is offline");
    };

    await enter();
    expect(screen.getByRole("alert").textContent).toContain("the first Galaxia is offline");
    expect(box().value).toBe(source);
    expect(box().disabled).toBe(false);
    expect(fake.made("agents.create")).toHaveLength(0);
    expect(fake.made("agents.send")).toHaveLength(0);
    expect(fake.made("layout.set_draft")).toHaveLength(0);

    act(() => useLauncher.setState({ machine: "galaxia:second", cwd: "/second/work" }));
    fake.answers["agents.stage_images"] = { text: destination };
    await enter();
    expect(fake.made("agents.stage_images")).toEqual([
      { draft: "t1", text: source.trim(), group: "demo", machine: "galaxia:first", alone: false },
      { draft: "t1", text: source.trim(), group: "demo", machine: "galaxia:second", alone: false },
    ]);
    expect(fake.made("agents.create")).toEqual([
      { group: "demo", cwd: "/second/work", harness: "claude", machine: "galaxia:second" },
    ]);
    expect(fake.made("agents.send")).toEqual([{ channel: NEW, text: destination, group: "demo" }]);
    expect(order().filter((call) => call.startsWith("agents."))).toEqual([
      "agents.stage_images",
      "agents.stage_images",
      "agents.create",
      "agents.send",
    ]);
  });

  it("keeps the message editable when an attachment fails", async () => {
    homeIs(home());
    tab({ draft: "Keep these words" });
    fake.answers["agents.upload"] = () => {
      throw failure("invalid", "unsupported image type");
    };
    const file = new File(["<svg/>"], "shot.svg", { type: "image/svg+xml" });
    await act(async () => void fireEvent.paste(box(), { clipboardData: { files: [file] } }));
    await vi.waitFor(() => expect(screen.getByRole("alert").textContent).toContain("unsupported image type"));
    expect(box().value).toBe("Keep these words");
    expect(box().readOnly).toBe(false);
    expect(fake.made("layout.set_draft")).toHaveLength(0);
  });

  it("draws its tab's draft and where things start: the list's top in the selected actor's group, its directory, the first harness", async () => {
    homeIs(home());
    tab({ draft: "half a thought" });
    await act(async () => {}); // (the apps read)
    expect(box().value).toBe("half a thought");
    expect([chip("in"), chip("group"), chip("dir"), chip("on")]).toEqual([
      "Top of the list",
      "demo",
      "~/demo",
      "Claude Code",
    ]);
    expect([...document.querySelectorAll(".nt-app")].map((b) => b.textContent)).toEqual([
      "Browser",
      "DocWriter",
      "Notepad",
      "Apps…",
    ]); // (none of Galaxia's own)
    fireEvent.change(box(), { target: { value: "half a thought, more" } });
    expect(fake.made("layout.set_draft").pop()).toEqual({
      text: "half a thought, more",
    }); // kept with the tab
    tab({ draft: "half a thought, more" }); // (the page's word of it, as it keeps it)
    tab({ tab: "t2", draft: "" }); // another new tab: its own draft, nothing chosen
    expect(box().value).toBe("");
    fireEvent.change(box(), { target: { value: "q" } }); // typed as a tab comes in sight, before the page's word of it:
    tab({ tab: "t3", draft: "" }); // kept, that tab's draft
    expect(box().value).toBe("q");
    expect(fake.made("layout.set_draft").pop()).toEqual({ text: "q" });
  });

  it("starts an actor on Enter where its line says: filed in its folder, sent what was typed, shown in this tab", async () => {
    homeIs(home());
    tab();
    act(() => useLauncher.setState({ place: { folder: 7 }, harness: "codex" })); // (picked from its chips)
    expect([chip("in"), chip("group")]).toEqual(["fixes", "demo"]); // (fixes': demo)
    fireEvent.change(box(), { target: { value: " Look at the parser " } });
    await enter();
    expect(order()).toEqual([
      "layout.set_draft",
      "agents.create",
      "layout.set_start",
      "tree.move",
      "layout.show",
      "agents.send",
    ]);
    expect(fake.made("agents.create")).toEqual([{ group: "demo", cwd: "~/demo", harness: "codex" }]);
    expect(fake.made("tree.move")).toEqual([{ to: "folder:7", items: [NEW], group: "demo" }]);
    expect(fake.made("layout.show")).toEqual([{ group: "demo", item: NEW, view: "files", tab: "t1" }]);
    expect(fake.made("agents.send")).toEqual([{ channel: NEW, text: "Look at the parser", group: "demo" }]);
    expect(box().value).toBe("");
    // the next new tab: where it started -- this browser's start pick, the page's -- on the home's default harness
    expect(fake.made("layout.set_start")).toEqual([{ place: { folder: 7 } }]);
    act(() => useLauncher.setState({ place: null, harness: null }));
    tab({ tab: "t2" });
    expect([chip("in"), chip("on")]).toEqual(["fixes", "Claude Code"]);
    // a start made since elsewhere (an agent, another browser): this browser's pick kept as it is
    const side = { ...home().gatherers[1] };
    side.agents = [
      ...side.agents,
      actor("z", "/h/side", 1, {
        session: { harness: "claude", created_at: "2031-01-01T00:00:00Z" },
      }),
    ];
    homeIs(home({ gatherers: [home().gatherers[0], side] }));
    tab({ tab: "t3" });
    expect([chip("in"), chip("on")]).toEqual(["fixes", "Claude Code"]);
    // the place picked gone (its group): where the home started something last; a harness kept from before not read
    tab({ tab: "t4", start: { place: { folder: null, group: "gone" }, harness: "codex" } });
    expect([chip("in"), chip("group"), chip("on")]).toEqual(["Top of the list", "side", "Claude Code"]);
    // the home's default harness Codex (Settings -> General's [start] harness, step 25): a new tab starts on it
    homeIs(home({ gatherers: [home().gatherers[0], side], start_harness: "codex" }));
    tab({ tab: "t5", start: { place: null, harness: null } });
    expect([chip("group"), chip("on")]).toEqual(["side", "Codex"]);
  });

  it("keeps a place picked from its chip as this browser's pick; one an earlier Launcher kept moved to the page once", async () => {
    homeIs(home());
    tab();
    await act(() => new Promise((r) => setTimeout(r, 5))); // (its box given the keyboard as the tab came: before)
    fireEvent.keyDown(document.querySelector('.nt-chip[data-pop="nt:in"]')!, { key: "Enter" });
    const fixes = (await screen.findAllByRole("menuitem")).find((m) => m.textContent?.startsWith("fixes"))!;
    fireEvent.click(fixes);
    expect(fake.made("layout.set_start")).toEqual([{ place: { folder: 7 } }]);
    // kept in its own storage by an earlier Launcher: moved into the page's pick where the page keeps none, then dropped
    stop();
    localStorage.setItem(
      "launcher-start",
      JSON.stringify({ place: { value: { g: "demo", folder: 7 }, after: 3 }, harness: "codex" }),
    );
    stop = start(fake.galaxia as unknown as PanelGalaxia);
    tab({ tab: "t2", start: { place: null, harness: null } });
    expect(fake.made("layout.set_start").pop()).toEqual({ place: { g: "demo", folder: 7 } }); // (its harness not)
    expect(localStorage.getItem("launcher-start")).toBeNull();
    expect([chip("in"), chip("group"), chip("on")]).toEqual(["fixes", "demo", "Claude Code"]); // (read as step 35's)
  });

  it("says why nothing started, keeping what was typed: refused, no harness, no group", async () => {
    homeIs(home());
    tab();
    fake.answers["agents.create"] = () => {
      throw failure("invalid", "no directory ~/demo");
    };
    fireEvent.change(box(), { target: { value: "try" } });
    await enter();
    expect(document.querySelector(".nt-err")!.textContent).toBe("Not started: no directory ~/demo");
    expect(box().value).toBe("try");
    expect(fake.made("layout.show")).toEqual([]);
    homeIs(home({ harnesses: [] }));
    await enter();
    expect(document.querySelector(".nt-err")!.textContent).toMatch(/^None of .* is set up/);
    expect(document.querySelector(".nt-none")!.textContent).toBe("No harness here");
    homeIs(home({ gatherers: [] }));
    await enter();
    expect(document.querySelector(".nt-err")!.textContent).toBe("Make a group first in Manage groups.");
  });

  it("shows the actor started whatever comes of its first message: refused, said over the page once it is shown", async () => {
    homeIs(home());
    tab();
    fake.answers["agents.send"] = () => {
      throw failure("refused", "its message box can't take it now");
    };
    fireEvent.change(box(), { target: { value: "Look at the parser" } });
    await enter();
    expect(order().slice(-3)).toEqual(["agents.send", "layout.show", "notify.say"]);
    expect(fake.made("layout.show")).toEqual([{ group: "demo", item: NEW, view: "files", tab: "t1" }]);
    expect(fake.made("notify.say")).toEqual([{ text: "Not sent: its message box can't take it now" }]);
    expect(box().value).toBe("");
    expect(document.querySelector(".nt-busy")).toBeNull();
  });

  it("opens the new chat while its first send is still pending", async () => {
    homeIs(home());
    tab();
    let sent: (v: unknown) => void = () => {};
    fake.answers["agents.send"] = () => new Promise((r) => (sent = r));
    fireEvent.change(box(), { target: { value: "Look at the parser" } });
    await enter();
    expect(fake.made("agents.send")).toHaveLength(1);
    expect(fake.made("layout.show")).toEqual([{ group: "demo", item: NEW, view: "files", tab: "t1" }]);
    expect(document.querySelector(".nt-busy")).toBeNull();
    await act(async () => sent({ channel: NEW, queued: true, terminal: false }));
    expect(fake.made("notify.say")).toEqual([]);
  });

  it("takes a directory from its box -- typed, or one its group's actors work in, a click away -- and starts there", async () => {
    const demo = { name: "demo", last: 5, agents: [actor("a", "/h/demo", 5), actor("b", "/h/demo/sub", 2)] };
    homeIs(home({ gatherers: [demo, home().gatherers[1]] }));
    tab();
    await act(() => new Promise((r) => setTimeout(r, 5))); // (its box given the keyboard as the tab came: before)
    fireEvent.click(document.querySelector('.nt-chip[data-pop="nt:dir"]')!);
    const dialog = await screen.findByRole("dialog", { name: "Working directory" });
    const input = screen.getByRole("textbox", { name: "Working directory" }) as HTMLInputElement;
    expect(input.value).toBe("~/demo");
    expect([...dialog.querySelectorAll(".folders button")].map((b) => b.getAttribute("title"))).toEqual([
      "~/demo",
      "~/demo/sub",
    ]);
    fireEvent.change(input, { target: { value: " " } });
    fireEvent.click(screen.getByRole("button", { name: "Use" }));
    expect(dialog.querySelector(".err")!.textContent).toBe("Which directory?"); // nothing typed: asked
    fireEvent.click(dialog.querySelector(".folders button[title='~/demo/sub']")!);
    fireEvent.keyDown(input, { key: "Enter" });
    expect(chip("dir")).toBe("~/demo/sub");
    expect(screen.queryByRole("dialog", { name: "Working directory" })).toBeNull();
    fireEvent.change(box(), { target: { value: "here" } });
    await enter();
    expect(fake.made("agents.create")).toEqual([{ group: "demo", cwd: "~/demo/sub", harness: "claude" }]);
  });

  it("keeps the directory it suggests while its place stays -- its group's actors working on move it not -- anew for another place, a new tab", async () => {
    const demo = (latest: string) => ({
      name: "demo",
      last: 5,
      agents: [actor("a", "/h/demo", latest === "a" ? 9 : 5), actor("b", "/h/demo/sub", latest === "b" ? 9 : 5)],
    });
    const homeWith = (latest: string) => home({ gatherers: [demo(latest), home().gatherers[1]] });
    homeIs(homeWith("a"));
    tab();
    expect(chip("dir")).toBe("~/demo");
    fireEvent.change(box(), { target: { value: "typing" } });
    homeIs(homeWith("b")); // b at work: the group's latest active actor now
    fireEvent.change(box(), { target: { value: "typing on" } });
    expect(chip("dir")).toBe("~/demo"); // as it was suggested
    await enter();
    expect(fake.made("agents.create")).toEqual([{ group: "demo", cwd: "~/demo", harness: "claude" }]);
    tab({ tab: "t2" }); // a new tab: the place's directory as it is now
    expect(chip("dir")).toBe("~/demo/sub");
    homeIs(homeWith("a"));
    expect(chip("dir")).toBe("~/demo/sub");
    act(() => useLauncher.setState({ place: { folder: null, group: "side" }, cwd: null })); // (another place)
    expect(chip("dir")).toBe("~/side");
    act(() => useLauncher.setState({ place: { folder: null, group: "demo" }, cwd: null }));
    expect(chip("dir")).toBe("~/demo"); // another place, then this one again: taken anew
  });

  it("starts one on its own, on the home's one database: filed in no folder", async () => {
    homeIs(home({ merged: true }));
    tab();
    act(() => useLauncher.setState({ group: "self:" })); // (picked under Group)
    expect([chip("in"), chip("group")]).toEqual(["Top of the list", "On its own"]);
    expect((document.querySelector(".nt-app") as HTMLButtonElement).disabled).toBe(true); // apps open in a group
    fireEvent.change(box(), { target: { value: "Something of its own" } });
    await enter();
    // (run under the selected actor's group, in the directory of the latest active actor of any)
    expect(fake.made("agents.create")).toEqual([{ group: "demo", cwd: "~/side", harness: "claude", alone: true }]);
    expect(fake.made("tree.move")).toEqual([]);
    expect(fake.made("layout.show")).toEqual([{ group: `self:${NEW}`, item: NEW, view: "files", tab: "t1" }]);
  });

  it("opens an app in this tab, a new one filed in its folder; one with an agent of its own started with it", async () => {
    homeIs(home());
    tab();
    await act(async () => {});
    act(() => useLauncher.setState({ place: { folder: 7 } }));
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Notepad" })));
    expect(fake.made("apps.open")).toEqual([{ app: "notepad", group: "demo", folder: "~/demo" }]);
    expect(fake.made("tree.move")).toEqual([{ to: "folder:7", items: ["app:i9"], group: "demo" }]);
    expect(fake.made("layout.show")).toEqual([{ group: "demo", item: "app:i9" }]);
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "DocWriter" })));
    expect(fake.made("apps.start")).toEqual([{ app: "docwriter", group: "demo", cwd: "~/demo", harness: "claude" }]);
    expect(fake.made("layout.show").slice(1)).toEqual([
      { group: "demo", item: "s8", view: "files" },
      { group: "demo", item: "app:i8" },
    ]);
    fake.answers["apps.open"] = () => {
      throw failure("refused", "not here");
    };
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Notepad" })));
    expect(document.querySelector(".nt-err")!.textContent).toBe("Notepad: not here");
    fireEvent.click(screen.getByRole("button", { name: "Apps…" }));
    expect(fake.made("ui.link")).toEqual([{ href: "ag://settings/apps" }]);
  });

  it("starts agents and apps on the selected same-server client", async () => {
    const machine = "galaxia:peer";
    homeIs(
      home({
        launch_instances: [
          { id: "peer", name: "Second Galaxia", machine: "vm", up: true },
          { id: "down", name: "Offline client", machine: "elsewhere", up: false },
        ],
      }),
    );
    tab();
    await act(async () => {});
    fireEvent.keyDown(document.querySelector('.nt-chip[data-pop="nt:machine"]')!, { key: "Enter" });
    const offline = screen.getByRole("menuitem", { name: /Offline client/ });
    expect(offline.hasAttribute("data-disabled")).toBe(true);
    fireEvent.click(screen.getByRole("menuitem", { name: /Second Galaxia/ }));
    expect(chip("machine")).toBe("Second Galaxia · vm");
    expect(chip("dir")).toBe("~");

    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Notepad" })));
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Browser" })));
    fireEvent.change(box(), { target: { value: "Look at this project" } });
    await enter();

    expect(fake.made("apps.open")).toEqual([{ app: "notepad", group: "demo", machine, folder: "~" }]);
    expect(fake.made("apps.start")).toEqual([{ app: "browser", group: "demo", machine, harness: "claude" }]);
    expect(fake.made("agents.create")).toEqual([{ group: "demo", machine, cwd: "~", harness: "claude" }]);
  });

  it("opens Files with the chosen client and its directory", async () => {
    fake.answers["apps.list"] = { apps: [{ name: "files", label: "Files" }] };
    homeIs(home({ machines: [{ name: "vm1", client: true, state: "reachable" }] }));
    tab();
    await act(async () => {});
    fireEvent.click(screen.getByRole("button", { name: "Files" }));
    fireEvent.change(screen.getByRole("combobox", { name: "Machine" }), { target: { value: "vm1" } });
    fireEvent.change(screen.getByRole("textbox", { name: "Folder" }), { target: { value: "/srv/project" } });
    await act(async () => void fireEvent.click(screen.getByRole("button", { name: "Open Files" })));
    expect(fake.made("apps.open")).toEqual([{ app: "files", group: "demo", folder: "/srv/project", machine: "vm1" }]);
  });

  it("(44.8) leaves an app's own agent in App agents unless a folder is picked on this tab for this launch", async () => {
    homeIs(home());
    pick = { place: { folder: 7 }, harness: null }; // a place remembered from an earlier start, none picked now
    tab();
    await act(async () => {});
    expect(chip("in")).toBe("fixes"); // (its line says where plain agents start: unchanged)
    const docWriter = () => act(async () => void fireEvent.click(screen.getByRole("button", { name: "DocWriter" })));
    await docWriter();
    expect(fake.made("apps.start")).toEqual([{ app: "docwriter", group: "demo", cwd: "~/demo", harness: "claude" }]);
    expect(fake.made("tree.move")).toEqual([]); // left where the platform filed it
    act(() => useLauncher.setState({ place: { folder: 7 } })); // picked under In now
    await docWriter();
    expect(fake.made("tree.move")).toEqual([{ to: "folder:7", items: ["s8"], group: "demo" }]);
  });

  it("lets the platform file Browser and pick its directory unless the user set one", async () => {
    homeIs(home());
    tab();
    await act(async () => {});
    act(() => useLauncher.setState({ place: { folder: 7 } }));
    const openBrowser = () => act(async () => void fireEvent.click(screen.getByRole("button", { name: "Browser" })));
    await openBrowser();
    act(() => useLauncher.setState({ cwd: "~/browser-work" }));
    await openBrowser();

    expect(fake.made("apps.start")).toEqual([
      { app: "browser", group: "demo", harness: "claude" },
      { app: "browser", group: "demo", harness: "claude", cwd: "~/browser-work" },
    ]);
    expect(fake.made("tree.move")).toEqual([]);
  });

  it("follows the home's changes, and takes it whole again when they don't fit", async () => {
    homeIs(home());
    tab();
    act(() => useLauncher.setState({ place: { folder: 7 } }));
    const renamed = [
      {
        kind: "node",
        id: ["folder:7"],
        put: {
          id: "folder:7",
          kind: "folder",
          parent: null,
          name: "Fixes 2",
          hidden: null,
          closed: null,
          group: "demo",
        },
      },
    ];
    act(() => fake.push("home.watch", { v: 2, base: 1, changes: renamed }));
    expect(chip("in")).toBe("Fixes 2");
    const watches = fake.streams("home.watch").length;
    const was = fake.stream("home.watch");
    act(() => was.push({ v: 9, base: 7, changes: renamed })); // (not of the home it has)
    expect(was.closed).toBe(true);
    await act(() => new Promise((r) => setTimeout(r, 0))); // (opened again at once: @galaxia/kit/home's followHome)
    expect(fake.streams("home.watch").length).toBe(watches + 1); // followed again, whole
    expect(fake.made("home.watch").pop()).toMatchObject({
      topics: expect.arrayContaining(["gatherers", "nodes", "items"]),
    });
  });
});
