// The list's form for a new actor (starts.ts's newForm, opened by the "+" menu's Agent line where no directory is
// known): what it offers is an actor's start -- a button for each harness, and Cancel. The apps are the "+" menu's own
// lines, each opening its own box; none is offered in the form (an app with its agent drawn there twice, once for each
// harness, its mark at its full size, and started on This Mac whatever machine the line picked).
import { describe, expect, it, vi } from "vitest";
import { harnessInfoOf } from "@galaxia/ui/home/testing";

// (jsdom has no matchMedia, which the list's hover card asks as its module loads)
vi.hoisted(() => {
  globalThis.matchMedia ??= ((q: string) => ({
    matches: false,
    media: q,
    addEventListener() {},
    removeEventListener() {},
  })) as never;
});
vi.mock("./features", () => ({ galaxia: { origin: "http://galaxia.test", system: {} } }));

import { state } from "../page/state";
import { setListPage } from "../list/link";
import { takeApps } from "./apps";
import { newForm } from "./starts";
import type { AppManifest } from "../list/types";

describe("the list's form for a new actor", () => {
  it("offers a button for each harness and Cancel, never the apps -- an app with an agent of its own neither", () => {
    setListPage({ page: { state, SNAPSHOT: false, PANE: false } } as never);
    state.home = {
      gatherers: [{ name: "test", agents: [] }],
      harnesses: ["claude", "codex"],
      harness_info: {
        claude: harnessInfoOf({ runs: true, mcp: true, label: "Claude Code" }),
        codex: harnessInfoOf({ runs: true, mcp: true, label: "Codex" }),
      },
      home_dir: "/h",
      cwd: "/h",
    } as unknown as typeof state.home;
    takeApps([
      { name: "browser", label: "Browser", mark: "browser.svg", agent: { offered: true }, opens_with_agent: true },
      { name: "slack", label: "Slack", mark: "slack.svg" },
    ] as unknown as AppManifest[]);
    state.adding = { gatherer: "test", harness: "claude", machine: "gcpt" } as typeof state.adding;
    const form = newForm();
    const buttons = [...form.querySelectorAll("button")].map((b) => b.value || b.textContent);
    expect(buttons).toEqual(["Cancel", "claude", "codex"]); // (each harness's button by what it starts)
    expect(form.querySelector(".app-mark")).toBeNull();
    expect(form.querySelector<HTMLButtonElement>("button.primary")?.value).toBe("claude");
    expect(form.querySelector(".desc")?.textContent).toBe("New actor in test · on gcpt");
  });
});
