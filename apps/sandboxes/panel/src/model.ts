// WHAT THE PANEL READS, as plain rules (the backend's `state`, the home followed): the machines -- this Mac first, each
// in words -- the places a task's commands can be sent from (each group's tasks, and its actors on their own: the
// list's, through @galaxia/ui/home/tasks), the executor window a task has now and the machine it runs on, the folder a
// machine's commands run in by default, and the form's fields for each kind of machine.
import type { AppItem, Ctx, Group, Home } from "@galaxia/ui/home/types";
import { isCoordinator } from "@galaxia/ui/home/status";
import { actorOf, actorTitle, taskApps, taskMembers, taskName, taskOf, tasksOf } from "@galaxia/ui/home/tasks";

export const LOCAL = "local";
export const EXECUTOR = "executor";

/** A machine as the backend's `state` says it: machines.list's, and what the app knows of one it added. */
export interface Machine {
  name: string;
  reach: string[];
  home: string | null;
  state: string;
  since: number | null;
  why: string | null;
  there: string | null;
  local: boolean;
  added_here: boolean;
  listed: boolean;
  kind?: string;
  hostname?: string;
  python?: string;
  home_dir?: string;
  container?: { name: string; host: string; image: string };
  copied?: { from: string; to: string; how: string; files: number; bytes: number };
}
export interface JobStep {
  text: string;
  state: "doing" | "done" | "failed";
  said: string;
}
export interface Job {
  id: string;
  what: "add" | "remove" | "run";
  machine: string;
  title: string;
  state: "running" | "done" | "failed";
  error: string;
  steps: JobStep[];
  started: number;
  ended: number | null;
  result: Record<string, unknown>;
  /** what it asks the user now, waiting for the answer (`answer`): a folder there already at its copy's place */
  asking?: Asking | null;
}
/** What a job asks: `folder` is there already on `machine`, where the folder `from` of this Mac was to be copied. */
export interface Asking {
  id: string;
  kind: "folder_there";
  folder: string;
  machine: string;
  from: string;
}
/** An answer to what job `job` asks, as `answer` takes it: copy into the folder there, into another (its full path
 * there: none yet, null), or not at all. */
export function answerBody(
  job: Pick<Job, "id">,
  choice: "into" | "other" | "skip",
  folder = "",
): Record<string, string> | null {
  if (choice !== "other") return { job: job.id, choice };
  const f = folder.trim();
  return f.startsWith("/") ? { job: job.id, choice, folder: f } : null;
}
export interface State {
  machines: Machine[];
  jobs: Job[];
}

/** An open window of the home (its `instances`): an app's instance, on a machine (none: this Mac). */
export interface Window {
  id: string;
  app: string;
  gatherer: string;
  folder: string | null;
  title: string;
  name: string;
  machine?: string;
}
/** The home as the panel follows it (home.watch's TOPICS). */
export type PanelHome = Home & { instances?: Record<string, Window>; home_dir?: string };
export const TOPICS = ["gatherers", "nodes", "items", "instances", "home_dir"];

/** A task, or an actor on its own: what a machine can be picked for. */
export interface Place {
  /** its key in the picker: `${group}\0t<n>`, or `${group}\0${channel}` */
  key: string;
  group: string;
  /** the task's number; null for an actor on its own */
  task: number | null;
  actor: string | null;
  name: string;
  /** how many actors are in it */
  actors: number;
  /** the executor window it has, if any: the one its commands run in now */
  executor: Window | null;
}
export const placeKey = (group: string, id: string): string => `${group}\u0000${id}`;

/** The rules' context over a home followed: a group's open windows, as AppItems (their manifest by name alone). */
export function ctxOf(home: PanelHome): Ctx {
  const wins = Object.values(home.instances || {});
  return {
    home,
    now: () => Date.now() / 1000,
    apps: (g: string): AppItem[] =>
      wins
        .filter((w) => w.gatherer === g)
        .map((w) => ({
          app: { name: w.app, label: w.app },
          id: w.id,
          title: w.title,
          name: w.name,
          folder: w.folder,
          group: g,
        })),
  };
}

/** Every task of every group, and every actor on its own that is not closed, each with its executor window. */
export function placesOf(home: PanelHome | null): Place[] {
  if (!home) return [];
  const ctx = ctxOf(home);
  const wins = home.instances || {};
  const out: Place[] = [];
  for (const g of home.gatherers as Group[]) {
    for (const t of tasksOf(ctx, g.name).tasks) {
      const members = taskMembers(ctx, g, t.id);
      const exe = taskApps(ctx, g, t.id).find((o) => o.app.name === EXECUTOR);
      out.push({
        key: placeKey(g.name, `t${t.id}`),
        group: g.name,
        task: t.id,
        actor: null,
        name: taskName(ctx, g, t),
        actors: members.length,
        executor: exe ? wins[exe.id] || null : null,
      });
    }
    for (const a of g.agents) {
      if (taskOf(ctx, g.name, a) !== null || isCoordinator(a) || a.status === "closed") continue;
      out.push({
        key: placeKey(g.name, a.channel),
        group: g.name,
        task: null,
        actor: a.channel,
        name: actorTitle(a),
        actors: 1,
        executor: null,
      });
    }
  }
  return out;
}

/** The place a link names (`task/<group>/<t<n> or a channel>`) -> its key, if it is one now. */
export function placeOfLink(places: Place[], group: string, id: string): Place | null {
  return places.find((p) => p.key === placeKey(group, id)) || null;
}

/** A group's name as shown: its own (the list's titles are its own business). */
export const groupShown = (home: PanelHome | null, group: string): string =>
  home && home.gatherers.length > 1 ? `${group} · ` : "";

/** What runs a place's commands now, in words. */
export function runsOn(p: Place): string {
  if (!p.executor) return "this Mac";
  const m = p.executor.machine || LOCAL;
  return `${m === LOCAL ? "this Mac" : m}, in ${p.executor.folder || "its folder"}`;
}

/** The machine's name as shown: this Mac's in words. */
export const machineShown = (m: Pick<Machine, "name">): string => (m.name === LOCAL ? "This Mac" : m.name);

/** What kind of machine it is, in a few words. */
export function kindOf(m: Machine, all: Machine[] = []): string {
  if (m.local) return "where Galaxia runs";
  if (m.kind === "container") {
    const host = m.container?.host || LOCAL;
    const on = all.find((x) => x.name === host);
    return `a container on ${on ? machineShown(on).replace("This Mac", "this Mac") : host}`;
  }
  if (m.kind === "ssh") return "a server over SSH";
  if (m.kind === "gcloud") return "a gcloud VM";
  if (m.kind === "command") return "reached by a command";
  return m.reach.length ? m.reach.join(" ") : "a machine";
}

/** Whether it can run commands now. */
export const reachable = (m: Machine): boolean => m.local || m.state === "reachable";

/** The folder a task's commands run in there, by default: the folder copied in, else the home folder there. */
export function defaultFolder(m: Machine | null, home: PanelHome | null): string {
  if (!m) return "";
  if (m.copied?.to) return m.copied.to;
  if (m.local) return home?.home_dir || "";
  return m.home_dir || "";
}

/** The tasks whose commands run on machine `name` now. */
export const runningOn = (places: Place[], name: string): Place[] =>
  places.filter((p) => p.executor && (p.executor.machine || LOCAL) === name);

// THE FORM: a new machine, by its kind

export type Kind = "ssh" | "gcloud" | "container" | "command";
export interface Field {
  key: string;
  label: string;
  hint?: string;
  optional?: boolean;
  placeholder?: string;
}
export const KINDS: { kind: Kind; label: string; about: string }[] = [
  { kind: "ssh", label: "Your server", about: "reached over SSH with your own keys" },
  { kind: "gcloud", label: "A gcloud VM", about: "reached with gcloud compute ssh, as you are logged in" },
  { kind: "container", label: "A container", about: "started for it here, on this Mac or on a machine above" },
  { kind: "command", label: "Any command", about: "one that runs Python there, as `ssh box python3` does" },
];
export const FIELDS: Record<Kind, Field[]> = {
  ssh: [
    { key: "host", label: "Server", placeholder: "example.com, or a name from ~/.ssh/config" },
    { key: "user", label: "User", optional: true },
    { key: "key", label: "Key file", optional: true, placeholder: "~/.ssh/id_ed25519" },
    { key: "port", label: "Port", optional: true, placeholder: "22" },
  ],
  gcloud: [
    { key: "zone", label: "Zone", placeholder: "us-central1-f" },
    { key: "instance", label: "VM", placeholder: "its instance name" },
    { key: "project", label: "Project" },
  ],
  container: [{ key: "image", label: "Image", optional: true, placeholder: "python:3.11-slim" }],
  command: [{ key: "command", label: "Command", placeholder: "ssh box python3" }],
};
/** What of a folder is copied in, in words (the backend's copying.py). */
export const COPIED =
  "In a git repository: the files git tracks, and new ones it doesn't ignore (no .git). Otherwise the whole folder.";

/** A form's values as sent to `add`: the kind's fields, its name, the folder to copy and Galaxia's folder there -- and
 * a container's machine (the form's `on`: its `host` is a server's), this Mac by default. */
export function addBody(kind: Kind, v: Record<string, string>): Record<string, string> {
  const keys = ["name", "folder", "dest", "home", ...FIELDS[kind].map((f) => f.key)];
  const out: Record<string, string> = { kind };
  for (const k of keys) if ((v[k] || "").trim()) out[k] = v[k].trim();
  if (kind === "container") out.host = (v.on || "").trim() || LOCAL;
  return out;
}

/** The fields a form still needs, in words (none: it can be sent). */
export function missing(kind: Kind, v: Record<string, string>): string[] {
  const need = [{ key: "name", label: "Name" }, ...FIELDS[kind].filter((f) => !f.optional)];
  return need.filter((f) => !(v[f.key] || "").trim()).map((f) => f.label);
}

/** When, in words: "since 10:42", "since Dec 3". */
export function since(t: number | null): string {
  if (!t) return "";
  const d = new Date(t * 1000),
    now = new Date();
  const same = d.toDateString() === now.toDateString();
  return same
    ? d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString([], { month: "short", day: "numeric" });
}

/** A machine's state, in words. */
export function stateOf(m: Machine): string {
  if (m.local) return "ready";
  if (!m.listed) return "not added";
  if (m.state === "reachable") return m.since ? `connected since ${since(m.since)}` : "connected";
  if (m.state === "connecting") return "connecting";
  return m.since ? `unreachable since ${since(m.since)}` : "unreachable";
}

/** An actor on its own, named. */
export function actorName(home: PanelHome, group: string, channel: string): string {
  const g = home.gatherers.find((x) => x.name === group);
  const a = g ? actorOf(g, channel) : null;
  return a ? actorTitle(a) : channel;
}
