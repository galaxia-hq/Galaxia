// UPDATES: Galaxia's own update, as Settings' Update shows it and starts it -- the work of the `galaxia update` command
// (galaxia/cli/update.py), run as jobs of the home's supervisor (the platform runs no program itself); what the home
// knows added to its plan: the agents an update touches, and the apps with a newer version. No other part imports it:
// main.ts hands it what it needs (UpdatesParts) and registers its answers with the gate. The system tier's calls,
// `manage_apps` (the installer's capability: an update installs Galaxia's newer code):
//
//     update.plan {tests?}            the command's plan (`--plan --json`: its repository fetched first; `tests`, the
//                                     go-live check's plan too -- slower, it readies the check's worktree) with the
//                                     home's open `agents` [{agent, name, group, status}] and the `apps` from git with
//                                     a newer commit [{name, label, commit, open}]. Kept for PLAN_KEPT seconds
//                                     (Settings asks each time its menu opens), not while an update runs.
//     update.start {to, force?, apps?}   the update to commit `to` started (`--start`: in a session of its own, so it
//                                     outlives the platform's restart, which it makes) -> {started, log} or
//                                     {started: false, why}
//     update.progress                 its progress, as the command keeps it in <home>/run/update.json; null: none ran
//
// The page reads update.progress while an update runs, across the platform's restart (its connection comes back to
// the new platform, which reads the same file).
import fs from "node:fs";
import path from "node:path";
import type { Answer } from "../interfaces/dispatch.ts";
import { AppError } from "../interfaces/dispatch.ts";
import type { Jobs } from "../interfaces/services.ts";
import { galaxiaPython } from "../shared/app_python.ts";

export const PART = "updates";
/** seconds a plan (without the tests') is kept and answered again */
export const PLAN_KEPT = 60;
/** seconds the command has: to fetch and plan; to plan the go-live check too; to start the update */
export const WAIT = { plan: 120, tests: 600, start: 60 };
/** an agent's statuses in which it is in a turn, or holds one open (a reply streaming may be cut) */
export const RUNNING = new Set(["starting", "running", "background", "asking"]);

type Row = Record<string, unknown>;

export interface UpdatesParts {
  /** the home's folder */
  home: string;
  /** the jobs of the home's supervisor */
  jobs: Jobs;
  /** the installer's catalog: the apps from git with a newer commit ({name: commit}), and each app installed with
   * its label and its windows open in each group */
  catalog: { updates(): Promise<Record<string, string>>; catalog(): Promise<Record<string, unknown>> };
  /** the agent service: its `agents`, the home's agents */
  agents: { call(op: string, args?: Record<string, unknown>): Promise<unknown> };
  /** the clock a plan is kept by, in seconds (default: the computer's) */
  now?: () => number;
  /** Galaxia's Python, the one `galaxia start` runs on (default: shared/app_python.ts's galaxiaPython) */
  python?: string;
  /** the environment the command runs in (default: the platform's) */
  env?: NodeJS.ProcessEnv;
}

export class Updates {
  private p: UpdatesParts;
  private kept: { at: number; plan: Row } | null = null;

  constructor(parts: UpdatesParts) {
    this.p = parts;
  }

  /** The command, `galaxia update <args> --json`, run to its end -> what it answered. */
  private async command(args: string[], wait: number): Promise<Row> {
    const env: NodeJS.ProcessEnv = { ...(this.p.env ?? process.env) };
    for (const k of ["PYTHONHOME", "VIRTUAL_ENV"]) delete env[k];
    const ran = await this.p.jobs.run(
      [this.p.python ?? galaxiaPython(), "-P", "-m", "galaxia.cli.update", "--home", this.p.home, ...args, "--json"],
      { wait, env, cwd: this.p.home },
    );
    if (ran.timedOut) throw new AppError(`galaxia update ${args[0]} took over ${wait} s`, 503, "gone");
    try {
      return JSON.parse(ran.stdout) as Row;
    } catch {
      throw new AppError(
        `galaxia update ${args[0]} said no plan: ${(ran.stderr || ran.stdout).trim().slice(-400) || `exit ${ran.code}`}`,
        503,
        "gone",
      );
    }
  }

  /** The plan (module doc): the command's, then the home's agents and the apps with a newer commit. */
  async plan(tests: boolean): Promise<Row> {
    const now = this.p.now ? this.p.now() : Date.now() / 1000;
    const running = this.progressNow()?.state === "running";
    if (!tests && !running && this.kept && now - this.kept.at < PLAN_KEPT) return this.kept.plan;
    const [plan, agents, apps] = await Promise.all([
      this.command(["--plan", ...(tests ? ["--tests"] : [])], tests ? WAIT.tests : WAIT.plan),
      this.agentsNow(),
      this.appsNewer(),
    ]);
    const out = { ...plan, agents, apps };
    if (!tests) this.kept = { at: now, plan: out };
    return out;
  }

  private async agentsNow(): Promise<Row[]> {
    let listed: Row[];
    try {
      listed = ((await this.p.agents.call("agents", {})) ?? []) as Row[];
    } catch {
      return [];
    }
    return listed
      .filter((a) => a.status !== "closed")
      .map((a) => ({ agent: a.agent, name: a.name ?? null, group: a.group, status: a.status }));
  }

  private async appsNewer(): Promise<Row[]> {
    let newer: Record<string, string>;
    let installed: Row[];
    try {
      const [n, c] = await Promise.all([this.p.catalog.updates(), this.p.catalog.catalog()]);
      [newer, installed] = [n, (c.installed ?? []) as Row[]];
    } catch {
      return [];
    }
    const named = new Map(installed.map((a) => [String(a.name), a]));
    return Object.entries(newer)
      .map(([name, commit]) => {
        const a = named.get(name);
        const open = Object.values((a?.open as Record<string, number> | undefined) ?? {}).reduce((x, y) => x + y, 0);
        return { name, label: a?.label ?? name, commit, open };
      })
      .sort((x, y) => String(x.label).localeCompare(String(y.label)));
  }

  /** The update started (module doc). */
  async start(to: string, force: boolean, apps: string[]): Promise<Row> {
    if (!/^[0-9a-f]{7,40}$/.test(to)) throw new AppError(`no commit: ${to}`, 400, "invalid");
    const bad = apps.find((a) => !/^[A-Za-z0-9_.-]+$/.test(a));
    if (bad !== undefined) throw new AppError(`no app: ${bad}`, 400, "invalid");
    this.kept = null;
    return this.command(
      ["--start", "--to", to, ...(force ? ["--force"] : []), ...(apps.length ? ["--apps", apps.join(",")] : [])],
      WAIT.start,
    );
  }

  /** The last update's progress, as the command keeps it; null where none ran. */
  progressNow(): Row | null {
    try {
      const got = JSON.parse(fs.readFileSync(path.join(this.p.home, "run", "update.json"), "utf8")) as unknown;
      return got && typeof got === "object" && !Array.isArray(got) ? (got as Row) : null;
    } catch {
      return null;
    }
  }

  answers(): Record<string, Answer> {
    return {
      "update.plan": (_c, a) => this.plan(a.tests === true),
      "update.start": (_c, a) =>
        this.start(String(a.to ?? ""), a.force === true, Array.isArray(a.apps) ? a.apps.map(String) : []),
      "update.progress": () => this.progressNow(),
    };
  }
}
