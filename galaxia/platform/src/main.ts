// THE PLATFORM IN TYPESCRIPT (DESIGN.md, "Step 15"): `node galaxia/platform/dist/platform.mjs --home H ...`, with the
// Python server's flags (application_layer/server/__main__.py), as the home's web service runs it -- the supervisor's
// (galaxia/cli/supervised.py: `--agents supervised`), or a test's (the harness's GALAXIA_TEST_SERVER). The only module
// that imports the parts (DESIGN.md, section 2, rule 1): it builds them in order and hands each the interfaces it needs.
//
// Built so far: the frame (step 15.2) -- front/ (HTTP and WebSockets, the page's files, each app's origin, the
// desktop link), gate/ (every call checked once and handed to its part), link/ (the agent service and the log service);
// step 15.3: places/ (titles, folders, coordinators' scopes, tasks, the agent layer's asking) and reader/ (saved, seen,
// hidden, avatars); step 15.9: installer/ (which apps are installed, the catalog, the first run, the agents' requests
// to install). The other parts' calls and routes answer "not here yet" (shared/phases.ts); what the installer's catalog
// shows that apps/ keeps is read, until it is here, by `standingIn` below.
//
//   --home DIR            Galaxia's home (GALAXIA_HOME, else ~/.galaxia)
//   --host H, --port N    where its page listens (127.0.0.1:4200; port 0: any free one)
//   --ready-file FILE     once it listens, its address (http://HOST:PORT) written there, whole or not at all
//   --agents supervised   its agent service the supervisor's: waited for, never started here; its lifeline watched
//                         (socket: the same, the agent service waited for; in-process, loopback: refused -- the
//                         platform reaches its agents over the socket alone, DESIGN.md section 5)
//   --clock-behind S      its clock, and its apps', held S seconds behind the computer's (a test's)
//   --live-updates        (default) its address told the agent service (`serve_at`) and kept in run/address.json
//   --watch-stdin         stopped once its standard input closes (a test's server)
//   --test-control        the harness's control routes (/_test/...)
//   --build, --no-build   in a checkout, the page built first where it is missing or older than its source
//   --routes              its routes listed, and stop
//   --first-run           (default) the home's first run: the apps of Galaxia's index it never had installed, in the
//                         background (installer/first_run.ts; --no-first-run: none, as the harness's platforms)
//   --open, --out         not here yet: --open said and let be, --out refused
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { parseArgs } from "node:util";
import { checkedOf, ON_TASK, settingValue, type Manifest } from "@galaxia/protocol";
import { parse as parseToml } from "smol-toml";
import { Front } from "./front/server.ts";
import { Gate, systemOf } from "./gate/gate.ts";
import { pageConnection, panelConnection } from "./gate/connection.ts";
import { Installer } from "./installer/installer.ts";
import { AgentLink } from "./link/agents.ts";
import { LogLink } from "./link/log.ts";
import { Places } from "./places/places.ts";
import type { Principal, Sockets } from "./protocols/gate.ts";
import type { CatalogParts } from "./protocols/installer.ts";
import type { AgentCalls } from "./protocols/link.ts";
import { Reader } from "./reader/reader.ts";
import { built, rootFrom } from "./shared/built.ts";
import { Changes } from "./shared/changes.ts";
import { Clock, CLOCK_ENV } from "./shared/clock.ts";
import { Home, homeFolder } from "./shared/home.ts";
import { notHereYet } from "./shared/phases.ts";
import { Store } from "./shared/store.ts";

const LIFELINE = "GALAXIA_SUPERVISOR_PID";

function say(line: string): void {
  process.stderr.write(`${line}\n`);
}

/** The parts, built and wired: what `main` serves, and what a test builds alone. */
export async function build(o: {
  home: string;
  host: string;
  port: number;
  clockBehind?: number;
  liveUpdates?: boolean;
  testControl?: boolean;
  root?: string;
  say?: (line: string) => void;
}) {
  const home = new Home(o.home);
  const at = built(o.root ?? rootFrom(import.meta.dirname));
  const clock = new Clock(o.clockBehind ?? 0);
  const changes = new Changes();
  const store = new Store(home.database);
  const gate = new Gate();
  const agents = new AgentLink({ home, say: o.say });
  const log = new LogLink(home);
  const installer = new Installer({
    home: home.folder,
    built: at,
    clock,
    changes,
    agents,
    parts: { ...standingIn(home, agents), onTask: (m): string => places.policy.of(m) }, // (places/' rule)
  });
  gate.answer("installer", installer.answers());
  const reader = new Reader({
    store,
    changes,
    avatars: path.join(at.static, "avatars"),
    agents,
    now: () => clock.now(),
  });
  const places = new Places({
    store,
    changes,
    agents,
    reader,
    installed: installer,
    settingsFile: home.settingsFile,
    now: () => clock.now(),
  });
  gate.instances = places.instanceAnswers.gateInstances(); // the instance a call names: places/'s
  const principal = (app: string, instanced: boolean): Principal | null => {
    const m = installer.found().apps.get(app);
    if (!m) return null;
    const firstParty = installer.firstParty(m);
    return {
      name: app,
      manifest: checkedOf(m),
      firstParty,
      instanced,
      serves: null,
    };
  };
  const sockets: Sockets = {
    page: (t) => pageConnection(gate, t),
    panel: (app, instance, t, origin) => {
      const who = principal(app, instance !== null);
      if (!who) return null;
      return panelConnection(gate, t, {
        app,
        who,
        instance,
        origin,
        system: systemOf(who.manifest, who.firstParty),
      });
    },
  };
  const front = new Front({
    host: o.host,
    port: o.port,
    home,
    built: at,
    installed: installer,
    sockets,
    instances: gate.instances,
    testControl: o.testControl,
  });
  reader.register(gate, front, agents);
  places.register(gate, front, agents);
  installer.routes(front);
  installer.follow(() => void front.listenApps(installer.found().apps.keys())); // (an app installed: its port)
  return {
    home,
    at,
    clock,
    changes,
    store,
    installer,
    gate,
    agents,
    log,
    front,
    reader,
    places,
  };
}

export async function main(argv = process.argv.slice(2)): Promise<number> {
  const { values: a } = parseArgs({
    args: argv,
    options: {
      home: { type: "string" },
      host: { type: "string", default: "127.0.0.1" },
      port: { type: "string", default: "4200" },
      open: { type: "boolean", default: false },
      out: { type: "string" },
      routes: { type: "boolean" },
      build: { type: "boolean", default: true },
      "first-run": { type: "boolean", default: true },
      "live-updates": { type: "boolean", default: true },
      agents: { type: "string", default: "socket" },
      "clock-behind": { type: "string", default: "0" },
      "ready-file": { type: "string" },
      "watch-stdin": { type: "boolean" },
      "test-control": { type: "boolean" },
    },
    strict: true,
    allowNegative: true,
  });
  const live = a["live-updates"] !== false;
  if (!["socket", "supervised", "in-process", "loopback"].includes(a.agents as string)) {
    say(`galaxia start: --agents: one of socket, in-process, loopback, supervised`);
    return 2;
  }
  if (a.agents === "in-process" || a.agents === "loopback") {
    say(
      `galaxia: the TypeScript platform reaches its agents over the agent service's socket alone (--agents ${a.agents}: none)`,
    );
    return 1;
  }
  if (a.out) {
    say("galaxia: --out is not here yet in the TypeScript platform (step 15.4: the home)");
    return 1;
  }
  const folder = homeFolder(a.home);
  process.env.GALAXIA_HOME = folder; // (and in all it starts)
  const behind = Number(a["clock-behind"]) || 0;
  if (behind) process.env[CLOCK_ENV] = String(behind);
  const parts = await build({
    home: folder,
    host: a.host as string,
    port: Number(a.port),
    clockBehind: behind,
    liveUpdates: live,
    testControl: !!a["test-control"],
  });
  if (a.routes) {
    parts.front.router.list().forEach(([m, p, owner]) => console.log(`${m.padEnd(6)}  ${p.padEnd(40)}  ${owner}`));
    return 0;
  }
  if (a.build) ensureBuilt(parts.at.root);
  if (a.agents === "supervised") lifeline();
  try {
    await parts.agents.open(); // the agent service waited for, as the Python platform waits before it binds
  } catch (err) {
    say(`galaxia: ${(err as Error).message}`);
    return 1;
  }
  parts.reader.rest.start(); // saved actors' processes put away when left unused
  parts.places.coordinators.followAtStart(); // every coordinator agent's scope set: the folders have it now
  let url: string;
  try {
    url = await parts.front.start();
  } catch (err) {
    say(`galaxia: cannot listen on ${a.host}:${a.port}: ${(err as Error).message}`);
    parts.agents.close();
    return 1;
  }
  let addressFile: string | null = null;
  if (live) {
    await parts.agents.serveAt(url).catch((err: Error) => say(`platform: serve_at: ${err.message}`));
    addressFile = parts.home.writeAddress(url, a.host as string);
  }
  let stopping = false;
  const stop = async () => {
    if (stopping) return;
    stopping = true;
    if (addressFile) parts.home.forgetAddress(addressFile, url);
    await Promise.race([parts.front.close(), new Promise((ok) => setTimeout(ok, 2000))]);
    parts.reader.rest.close();
    parts.agents.close();
    parts.log.close();
    process.exit(0);
  };
  for (const sig of ["SIGTERM", "SIGHUP", "SIGINT"] as const) process.on(sig, () => void stop());
  if (a["watch-stdin"]) {
    process.stdin.on("end", () => void stop());
    process.stdin.on("error", () => void stop());
    process.stdin.resume();
  }
  const updates = await parts.agents.call("listening").catch(() => "?");
  say(`platform: ${url}/  (home ${folder}; live from ${String(updates)}; Ctrl-C to stop)`);
  if (a["ready-file"]) {
    const file = a["ready-file"] as string;
    fs.writeFileSync(`${file}.tmp`, `${url}\n`);
    fs.renameSync(`${file}.tmp`, file);
  }
  if (a["first-run"]) parts.installer.startFirstRun(); // (the index's defaults, in the background)
  if (a.open) say(`galaxia: open ${url}/ yourself (--open is not here yet in the TypeScript platform)`);
  return -1; // serving: the process goes on until stopped
}

/** What the installer's catalog shows that apps/ (step 15.5) keeps, until it is here: its rules read only, as the
 * Python server's app_settings.py reads <home>/app_settings.json -- none of its writes (a setting's first value taken
 * from config.toml is shown, not kept); no backend runs yet, so none failed; an answer to an agent's request is not
 * told in its conversation (its `galaxia apps` reads it). And places/' instances: none opened yet, so none open; what
 * an app may be given on a task (app_policy.py's `allowed`: its own rule, read where places/ keeps it private). Each
 * replaced by its part's as it lands; what adding an app to a task does now is places/' already (main's `onTask`). */
function standingIn(home: Home, agents: AgentCalls): Omit<CatalogParts, "onTask"> {
  const chosen = (): Record<string, Record<string, unknown>> => {
    try {
      const got: unknown = JSON.parse(fs.readFileSync(home.settingsFile, "utf8"));
      if (!got || typeof got !== "object" || Array.isArray(got)) return {};
      return Object.fromEntries(
        Object.entries(got).filter(([, v]) => v && typeof v === "object" && !Array.isArray(v)),
      ) as Record<string, Record<string, unknown>>;
    } catch {
      return {};
    }
  };
  const allowed = (m: Manifest, v: unknown) => ON_TASK.includes(v as string) && !(v === "join" && m.access === "group");
  const config = async (key: string): Promise<unknown> => {
    const dot = key.indexOf("."); // (key.partition("."))
    const [section, name] = dot < 0 ? [key, ""] : [key.slice(0, dot), key.slice(dot + 1)];
    try {
      const text = String(((await agents.call("config")) as Record<string, unknown>)?.text || "");
      const got = (parseToml(text) as Record<string, unknown>)[section];
      return got && typeof got === "object" && !Array.isArray(got) ? (got as Record<string, unknown>)[name] : undefined;
    } catch {
      return undefined;
    }
  };
  return {
    failed: () => null,
    opensWithAgent: (m) => {
      if (!m.agent.offered) return false;
      const agent = chosen()[m.name]?.agent;
      return typeof agent === "boolean" ? agent : true;
    },
    onTaskAllowed: allowed,
    settingsOf: async (m) => {
      const kept = chosen()[m.name]?.settings;
      const values: Record<string, unknown> = {};
      for (const x of m.settings) {
        if (kept && typeof kept === "object" && !Array.isArray(kept) && Object.hasOwn(kept, x.name)) {
          try {
            values[x.name] = settingValue(x, (kept as Record<string, unknown>)[x.name]);
            continue;
          } catch {
            // (a value its newer version no longer takes: its default)
          }
        } else if (x.from_config) {
          try {
            const got = await config(x.from_config);
            if (got !== undefined && got !== null) {
              values[x.name] = settingValue(x, got);
              continue;
            }
          } catch {
            // (its default)
          }
        }
        values[x.name] = x.default;
      }
      return m.settings.map((x) => ({
        name: x.name,
        label: x.label,
        type: x.type,
        default: x.default,
        description: x.description,
        choices: [...x.choices],
        value: x.name in values ? values[x.name] : x.default,
      }));
    },
    open: async () => ({}),
    tellAgent: async () => {
      throw new Error(notHereYet("an agent told", "apps"));
    },
  };
}

/** Stopped, as a SIGTERM stops it, once its parent is no longer the supervisor that started it (galaxia/core/
 * lifeline.py): where this process is the supervisor's child. */
function lifeline(): void {
  const parent = Number(process.env[LIFELINE] || 0);
  if (!parent || process.ppid !== parent) return;
  const timer = setInterval(() => {
    if (process.ppid === parent) return;
    clearInterval(timer);
    say(`pid ${process.pid}: its supervisor (${parent}) is gone: ending`);
    process.kill(process.pid, "SIGTERM");
    setTimeout(() => process.exit(1), 15_000).unref();
  }, 1000);
  timer.unref();
}

/** In a checkout, the page built where it is missing or older than its source (build.mjs --ensure), said as the
 * Python platform says it. */
function ensureBuilt(root: string): void {
  const script = path.join(root, "build.mjs");
  if (!fs.existsSync(path.join(root, "pnpm-workspace.yaml")) || !fs.existsSync(script)) return;
  const got = spawnSync(process.execPath, [script, "--ensure"], {
    cwd: root,
    encoding: "utf8",
    stdio: ["ignore", "pipe", "inherit"],
  });
  for (const line of (got.stdout || "").split("\n")) if (line.trim()) say(`galaxia: ${line.trim()}`);
}

if (process.argv[1] && fs.realpathSync(process.argv[1]) === fs.realpathSync(import.meta.filename)) {
  main().then(
    (code) => {
      if (code >= 0) process.exit(code);
    },
    (err: Error) => {
      say(`galaxia: ${err.stack || err.message}`);
      process.exit(1);
    },
  );
}
