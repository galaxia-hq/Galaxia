// Settings' Machines (MachinesPage.tsx, store.ts, model.ts): the machines, This Mac first, each in words; adding one by
// its kind (the form's fields as machines.create takes them, a folder copied in); a job's steps as it goes, and what it
// asks answered; removing one Galaxia added, asked first -- one added otherwise says how instead; (27.3) this Mac lent
// to a home started there only once asked, and taken back.
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { fakeGalaxia } from "../testing";
import { MachinesPage } from "./MachinesPage";
import { createArgs, homeMachine, kindOf, machinesOf, missing, nameOf, stateOf } from "./model";
import { showing, useMachines } from "./store";
import type { Details, Job, Listed } from "./types";

const LISTED: Listed[] = [
  { name: "local", reach: [], home: "/h", state: "reachable", since: null, why: null, there: "/h" },
  {
    name: "vm",
    reach: ["gcloud", "compute", "ssh", "vm", "python3"],
    home: "~/.galaxia-node",
    state: "reachable",
    since: 1_700_000_000,
    why: null,
    there: "/home/u/.galaxia-node",
  },
  {
    name: "box",
    reach: ["ssh", "box", "python3"],
    home: "~/.galaxia-node",
    state: "unreachable",
    since: 1_700_000_000,
    why: "ssh: connect to host box port 22: Connection refused",
    there: null,
  },
];
const DETAILS: Details[] = [
  {
    name: "vm",
    listed: true,
    made: true,
    kind: "gcloud",
    python: "3.11.2",
    hostname: "instance-1",
    home_dir: "/home/u",
    made_home: true,
    added: 1_700_000_000,
    container: null,
    copied: null,
  },
  {
    name: "box",
    listed: true,
    made: false,
    kind: null,
    python: "3.9.6",
    hostname: "box",
    home_dir: null,
    made_home: null,
    added: null,
    container: null,
    copied: null,
  },
  {
    name: "c1",
    listed: false,
    made: true,
    kind: "container",
    python: "3.11.16",
    hostname: "c0ffee",
    home_dir: "/root",
    made_home: true,
    added: 1_700_000_000,
    container: { name: "galaxia-c1", host: "vm", image: "python:3.11-slim" },
    copied: { from: "/work/p", to: "/root/p", how: "git", files: 4, bytes: 52 },
  },
];
const RUNNING: Job = {
  id: "j1",
  what: "add",
  machine: "c2",
  title: "Adding c2, a container on vm",
  state: "running",
  error: "",
  steps: [
    { text: "Starting a container from python:3.11-slim", state: "done", said: "" },
    { text: "Checking Python there", state: "done", said: "Python 3.11.16 on c0ffee" },
    { text: "Asking where to copy it: /root/p is there already", state: "doing", said: "" },
  ],
  started: 1_700_000_000,
  ended: null,
  result: {},
  asking: { id: "q1", kind: "folder_there", folder: "/root/p", machine: "c2", source: "/work/p" },
};

function page(answers: Record<string, unknown> = {}) {
  const fake = fakeGalaxia({
    "machines.list": LISTED,
    "machines.details": DETAILS,
    "machines.jobs": [],
    ...answers,
  });
  render(<MachinesPage />);
  return fake;
}
const settle = () => act(async () => new Promise((r) => setTimeout(r, 0)));
const made = (fake: ReturnType<typeof fakeGalaxia>, call: string) => fake.made(call);

beforeEach(() =>
  useMachines.setState({ machines: null, jobs: [], servers: {}, error: "", adding: false, opened: null }),
);
afterEach(() => {
  showing(false);
  cleanup();
});

describe("the rules", () => {
  it("lists This Mac first, then each machine with what is known of it, then one added and listed no more", () => {
    const all = machinesOf(LISTED, DETAILS);
    expect(all.map((m) => [m.name, m.listed, m.made])).toEqual([
      ["local", true, false],
      ["vm", true, true],
      ["box", true, false],
      ["c1", false, true],
    ]);
    expect(all.map((m) => kindOf(m, all))).toEqual([
      "where Galaxia runs",
      "a gcloud VM",
      "added with galaxia machines add",
      "a container on vm",
    ]);
    expect(stateOf(all[3])).toBe("not added");
    expect(stateOf(all[2])).toMatch(/^unreachable since /);
  });

  it("makes the form's values machines.create's arguments, a container on This Mac by default", () => {
    expect(createArgs("ssh", { name: " box ", host: "example.com", user: "", port: "2222", folder: "~/p" })).toEqual([
      "box",
      "ssh",
      { fields: { host: "example.com", port: "2222" }, folder: "~/p" },
    ]);
    expect(createArgs("container", { name: "c", image: "" })).toEqual(["c", "container", { fields: { on: "local" } }]);
    expect(missing("gcloud", { name: "vm", zone: "z" })).toEqual(["VM", "Project"]);
  });

  it("names the home's own machine as the home calls it (step 27: a home started on a machine), else This Mac", () => {
    const all = machinesOf(LISTED, DETAILS);
    expect([nameOf(all[0]), homeMachine(all)]).toEqual(["This Mac", "this Mac"]);
    const there = machinesOf([{ ...LISTED[0], label: "gcpvm" }, ...LISTED.slice(1)], DETAILS);
    expect([nameOf(there[0]), homeMachine(there), nameOf(there[1])]).toEqual(["gcpvm", "gcpvm", "vm"]);
    const container = { ...there[3], container: { host: "local" } } as (typeof there)[number];
    expect(kindOf(container, there)).toBe("a container on gcpvm");
  });
});

describe("the page", () => {
  it("shows each machine: connected or since when, its Python, Remove only where Galaxia added it", async () => {
    page();
    await settle();
    const rows = [...document.querySelectorAll<HTMLElement>(".mc-row")];
    expect(rows.map((r) => r.dataset.machine)).toEqual(["local", "vm", "box", "c1"]);
    const [mac, vm, box, c1] = rows;
    expect(within(mac).getByText("This Mac")).toBeTruthy();
    expect(within(mac).queryByRole("button", { name: "Remove" })).toBeNull();
    expect(vm.textContent).toContain("connected since");
    expect(vm.textContent).toContain("Python 3.11.2 on instance-1");
    expect(within(vm).getByRole("button", { name: "Remove" })).toBeTruthy();
    expect(box.textContent).toContain("Connection refused");
    expect(box.textContent).toContain("galaxia machines remove box");
    expect(within(box).queryByRole("button", { name: "Remove" })).toBeNull();
    expect(c1.textContent).toContain("/work/p copied to /root/p");
    expect(c1.textContent).toContain("not added");
  });

  it("says the agents running on each: those whose own executor is there (25.3)", async () => {
    const instances = {
      x1: { id: "x1", app: "executor", gatherer: "g", folder: "~/p", machine: "vm", agent: "a1" },
      x2: { id: "x2", app: "executor", gatherer: "g", folder: "/w", agent: "a2" },
      x3: { id: "x3", app: "executor", gatherer: "g", folder: "~/q", machine: "vm" }, // (the user's: no agent's own)
      n1: { id: "n1", app: "notes", gatherer: "g", folder: null, machine: "vm", agent: "a3" }, // (no executor)
    };
    const gatherers = [
      { name: "g", agents: [{ channel: "a1", name: { text: "Parser", by: "user" } }, { channel: "a2" }] },
    ];
    const fake = page({
      "home.read": { instances, gatherers },
      "apps.list": { apps: [{ name: "executor", executor: true }, { name: "notes" }], broken: [] },
    });
    await settle();
    const row = (name: string) => document.querySelector<HTMLElement>(`.mc-row[data-machine="${name}"] .mc-agents`);
    expect(row("vm")?.textContent).toBe("1 agent runs here: Parser");
    expect(row("local")?.textContent).toBe("1 agent runs here: No message yet");
    expect(row("box")?.textContent).toBe("No agent runs here");
    expect(row("c1")).toBeNull(); // (listed no more)
    expect(made(fake, "home.read")).toEqual([{ topics: ["instances", "gatherers"] }]);
    // removing one with agents running there says they run on This Mac again
    const vm = document.querySelector<HTMLElement>('.mc-row[data-machine="vm"]')!;
    fireEvent.click(within(vm).getByRole("button", { name: "Remove" }));
    expect(within(vm).getByRole("group", { name: "Remove vm" }).textContent).toContain(
      "Remove vm? Its agents run their commands on this Mac again;",
    );
  });

  it("removes one Galaxia added once asked, saying what goes with it", async () => {
    const fake = page({ "machines.delete": { ...RUNNING, what: "remove", machine: "c1", asking: null } });
    await settle();
    const c1 = document.querySelector<HTMLElement>('.mc-row[data-machine="c1"]')!;
    fireEvent.click(within(c1).getByRole("button", { name: "Remove" }));
    const ask = within(c1).getByRole("group", { name: "Remove c1" });
    expect(ask.textContent).toContain("Remove c1? Its container is deleted.");
    expect(made(fake, "machines.delete")).toEqual([]);
    fireEvent.click(within(ask).getByRole("button", { name: "Remove" }));
    await settle();
    expect(made(fake, "machines.delete")).toEqual([{ name: "c1" }]);
  });

  it("adds a machine by its kind: a container on a machine here, a folder copied in", async () => {
    const fake = page({ "machines.create": { ...RUNNING, asking: null } });
    await settle();
    fireEvent.click(screen.getByRole("button", { name: "Add a machine" }));
    const form = screen.getByRole("form", { name: "Add a machine" });
    expect(within(form).getByText("Needs: Name, Server")).toBeTruthy();
    fireEvent.click(within(form).getByText("A container"));
    const type = (name: string, value: string) =>
      fireEvent.change(form.querySelector(`[name="${name}"]`)!, { target: { value } });
    type("name", "c2");
    type("on", "vm");
    type("folder", "/work/p");
    // the machines a container can run on: This Mac and each connected one that is not a container
    expect([...form.querySelectorAll<HTMLOptionElement>('[name="on"] option')].map((o) => o.value)).toEqual([
      "local",
      "vm",
    ]);
    fireEvent.click(within(form).getByRole("button", { name: "Add" }));
    await settle();
    expect(made(fake, "machines.create")).toEqual([
      { name: "c2", kind: "container", fields: { on: "vm" }, folder: "/work/p" },
    ]);
    expect(screen.queryByRole("form", { name: "Add a machine" })).toBeNull(); // (sent: the form closed)
  });

  it("says why an add was refused, the form kept", async () => {
    page({
      "machines.create": () => {
        throw new Error("the name: vm is taken");
      },
    });
    await settle();
    fireEvent.click(screen.getByRole("button", { name: "Add a machine" }));
    const form = screen.getByRole("form", { name: "Add a machine" });
    fireEvent.change(form.querySelector('[name="name"]')!, { target: { value: "vm" } });
    fireEvent.change(form.querySelector('[name="host"]')!, { target: { value: "example.com" } });
    fireEvent.click(within(form).getByRole("button", { name: "Add" }));
    await settle();
    expect(screen.getByRole("alert").textContent).toContain("the name: vm is taken");
    expect(screen.getByRole("form", { name: "Add a machine" })).toBeTruthy();
  });

  it("shows a job's steps as it goes, and answers what it asks: another folder there", async () => {
    const fake = page({ "machines.jobs": [RUNNING], "machines.answer": { ...RUNNING, asking: null } });
    await settle();
    const job = document.querySelector<HTMLElement>('.mc-job[data-machine="c2"]')!;
    expect(job.textContent).toContain("Adding c2, a container on vm");
    expect(job.textContent).toContain("Python 3.11.16 on c0ffee");
    const ask = within(job).getByRole("group", { name: "Where to copy it" });
    expect(ask.textContent).toContain("/root/p is already on c2. Copy /work/p into it?");
    fireEvent.click(within(ask).getByRole("button", { name: "Another folder" }));
    const there = within(ask).getByRole("textbox", { name: "Folder there" });
    fireEvent.change(there, { target: { value: "relative" } });
    expect(within(ask).getByRole("button", { name: "Copy there" }).hasAttribute("disabled")).toBe(true);
    fireEvent.change(there, { target: { value: "/root/p2" } });
    fireEvent.click(within(ask).getByRole("button", { name: "Copy there" }));
    await settle();
    expect(made(fake, "machines.answer")).toEqual([{ job: "j1", choice: "other", folder: "/root/p2" }]);
  });

  it("(step 27) starts a Galaxia home on a connected machine once asked, saying what it does", async () => {
    const fake = page({ "machines.servers": [], "machines.serve": { ...RUNNING, what: "serve", asking: null } });
    await settle();
    const vm = document.querySelector<HTMLElement>('.mc-row[data-machine="vm"]')!;
    const box = document.querySelector<HTMLElement>('.mc-row[data-machine="box"]')!;
    // not reachable: nothing to start there now; This Mac: its home is the one running
    expect(within(box).getByRole("button", { name: "Start Galaxia there" }).hasAttribute("disabled")).toBe(true);
    const here = document.querySelector<HTMLElement>('.mc-row[data-machine="local"]')!;
    expect(within(here).queryByRole("button", { name: "Start Galaxia there" })).toBeNull();
    fireEvent.click(within(vm).getByRole("button", { name: "Start Galaxia there" }));
    const ask = within(vm).getByRole("group", { name: "Start Galaxia on vm" });
    expect(ask.textContent).toContain("Copies this Galaxia to ~/galaxia on vm");
    expect(made(fake, "machines.serve")).toEqual([]);
    fireEvent.click(within(ask).getByRole("button", { name: "Start" }));
    await settle();
    expect(made(fake, "machines.serve")).toEqual([{ name: "vm" }]);
  });

  it("(step 27) shows a home started there, and stops it once asked", async () => {
    const fake = page({
      "machines.servers": [
        {
          machine: "vm",
          state: "running",
          code: "/home/u/galaxia",
          home: "~/.galaxia",
          port: 4200,
          address: "http://127.0.0.1:4200",
          started: 1_700_000_000,
          commit: "abc",
        },
      ],
      "machines.unserve": { ...RUNNING, what: "unserve", machine: "vm", asking: null },
    });
    await settle();
    const vm = document.querySelector<HTMLElement>('.mc-row[data-machine="vm"]')!;
    expect(vm.querySelector(".mc-home")!.textContent).toContain("Galaxia's own home runs here (~/.galaxia, port 4200)");
    expect(within(vm).queryByRole("button", { name: "Start Galaxia there" })).toBeNull();
    fireEvent.click(within(vm).getByRole("button", { name: "Stop" }));
    const ask = within(vm).getByRole("group", { name: "Stop Galaxia on vm" });
    expect(ask.textContent).toContain("Its folders stay on vm");
    fireEvent.click(within(ask).getByRole("button", { name: "Stop" }));
    await settle();
    expect(made(fake, "machines.unserve")).toEqual([{ name: "vm" }]);
  });

  it("(step 27.2) connects to a home running there: a window opened, shown as a tab -- or its address, refused", async () => {
    const server = {
      machine: "vm",
      state: "running",
      code: "/home/u/galaxia",
      home: "~/.galaxia",
      port: 4200,
      address: "http://127.0.0.1:4200",
      started: 1_700_000_000,
      commit: "abc",
    };
    const fake = page({
      "machines.servers": [server],
      "machines.connect": { machine: "vm", url: "http://127.0.0.1:53725", folder: "/h/windows/vm" },
    });
    const opened: string[] = [];
    const had = window.open;
    window.open = ((url: string) => (opened.push(url), null)) as typeof window.open; // (the browser refuses it)
    try {
      await settle();
      const vm = document.querySelector<HTMLElement>('.mc-row[data-machine="vm"]')!;
      fireEvent.click(within(vm).getByRole("button", { name: "Connect" }));
      await settle();
      expect(made(fake, "machines.connect")).toEqual([{ name: "vm" }]);
      expect(opened).toEqual(["http://127.0.0.1:53725/"]);
      expect(screen.getByRole("status").textContent).toContain("The window onto vm's Galaxia is open");
      expect(screen.getByRole("link", { name: "http://127.0.0.1:53725/" })).toBeTruthy();
    } finally {
      window.open = had;
    }
  });

  it("(step 27.3) lends this Mac to a home running there only once asked, saying what it grants; takes it back at once", async () => {
    const server = {
      machine: "vm",
      state: "running",
      code: "/home/u/galaxia",
      home: "~/.galaxia",
      port: 4200,
      address: "http://127.0.0.1:4200",
      started: 1_700_000_000,
      commit: "abc",
    };
    const fake = page({
      "machines.servers": [server],
      "machines.lend": { ...RUNNING, what: "lend", machine: "vm", asking: null },
    });
    await settle();
    const vm = document.querySelector<HTMLElement>('.mc-row[data-machine="vm"]')!;
    const off = within(vm).getByRole("switch") as HTMLInputElement;
    expect(off.checked).toBe(false);
    expect(vm.querySelector(".mc-lend")!.textContent).toContain("Let its agents and apps run programs on this Mac");
    fireEvent.click(off);
    const ask = within(vm).getByRole("group", { name: "Lend this Mac to Galaxia on vm" });
    expect(ask.textContent).toContain("its agents included, can then run programs on this Mac as you");
    expect(made(fake, "machines.lend")).toEqual([]);
    fireEvent.click(within(ask).getByRole("button", { name: "Cancel" }));
    expect(within(vm).queryByRole("group", { name: "Lend this Mac to Galaxia on vm" })).toBeNull();
    fireEvent.click(within(vm).getByRole("switch"));
    fireEvent.click(within(vm).getByRole("button", { name: "Allow" }));
    await settle();
    expect(made(fake, "machines.lend")).toEqual([{ name: "vm" }]);

    cleanup();
    const lent = page({
      "machines.servers": [{ ...server, lent: "seps-mac" }],
      "machines.unlend": { ...RUNNING, what: "unlend", machine: "vm", asking: null },
    });
    await settle();
    const row = document.querySelector<HTMLElement>('.mc-row[data-machine="vm"]')!;
    const on = within(row).getByRole("switch") as HTMLInputElement;
    expect(on.checked).toBe(true);
    expect(row.querySelector(".mc-lend")!.textContent).toContain("listed there as seps-mac");
    fireEvent.click(on);
    await settle();
    expect(made(lent, "machines.unlend")).toEqual([{ name: "vm" }]);
  });

  it("(step 27.2) offers no Connect while the home there is stopped", async () => {
    page({
      "machines.servers": [
        {
          machine: "vm",
          state: "stopped",
          code: null,
          home: "~/.galaxia",
          port: 4200,
          address: null,
          started: null,
          commit: null,
        },
      ],
    });
    await settle();
    const vm = document.querySelector<HTMLElement>('.mc-row[data-machine="vm"]')!;
    expect(within(vm).queryByRole("button", { name: "Connect" })).toBeNull();
    expect(within(vm).getByRole("button", { name: "Start it again" })).toBeTruthy();
  });

  it("(step 32.1) shows a client that dialed in as one: no reach, no home to start there, how it leaves", async () => {
    const mac1: Listed = {
      name: "mac1",
      reach: ["/g/.venv/bin/python", "-m", "galaxia.core.link.back", "/far/run/back.sock", "python3"],
      home: "/c/windows/srv/node",
      state: "reachable",
      since: 1_700_000_000,
      why: null,
      there: "/c/windows/srv/node",
      dialed: true,
    };
    page({ "machines.list": [...LISTED, mac1], "machines.servers": [] });
    await settle();
    const row = document.querySelector<HTMLElement>('.mc-row[data-machine="mac1"]')!;
    expect(row.querySelector(".mc-kind")!.textContent).toBe("a client that connected here");
    expect(row.textContent).not.toContain("galaxia.core.link.back");
    expect(row.textContent).toContain("It leaves with galaxia client stop on that machine");
    expect(within(row).queryByRole("button", { name: "Start Galaxia there" })).toBeNull();
    const vm = document.querySelector<HTMLElement>('.mc-row[data-machine="vm"]')!;
    expect(within(vm).getByRole("button", { name: "Start Galaxia there" })).toBeTruthy(); // (a machine as before)
  });

  it("(step 27) a platform without the homes' call shows the machines all the same", async () => {
    page({
      "machines.servers": () => {
        throw new Error("no such call");
      },
    });
    await settle();
    expect(document.querySelectorAll(".mc-row").length).toBe(4);
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
