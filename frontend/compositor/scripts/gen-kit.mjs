// What the panel kit takes from the `galaxia` object's definition (application_layer/galaxia_app/galaxia_app/definition.py),
// generated from it -- `python -m galaxia_app.schema`, its JSON -- so the panel's object has the backend's calls, with
// the same names, and the page answers each:
//
//   application_layer/app_kit/js/galaxia.js     the kit's list of calls and handlers: the part between its "generated"
//                                               lines (the rest of the file is written by hand)
//   application_layer/app_kit/js/galaxia.d.ts   the panel's `galaxia` object, as TypeScript declarations
//   application_layer/app_kit/js/galaxia-system.d.ts   the system tier's calls (`galaxia.system`), Galaxia's own apps'
//                                               alone: declared apart, so no other app's types show them
//   src/features/apps/galaxia-calls.gen.ts      the same list for the page (features/apps/calls.ts answers each)
//
//   pnpm gen:kit      write them
//   pnpm check:kit    each as it would be written compared with the one there: different, an error (CI's check)
//
// The JavaScript names are the definition's, camelCase where it has snake_case: `ui.native_place` is
// `galaxia.ui.nativePlace`, `links.on_open` is `galaxia.links.onOpen`. A call's required parameters are its arguments,
// in the definition's order; its optional ones, by name, an object after them. The definition is this checkout's, run
// on AG_PYTHON if it is set, else on the repository's own environment (.venv/bin/python at its root -- a worktree's
// own, else its main checkout's), else on python3; one with no tomllib (before 3.11) is refused, saying so.
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import * as prettier from "prettier";

const ROOT = path.resolve(import.meta.dirname, "../../..");
const KIT = path.join(ROOT, "application_layer/app_kit/js/galaxia.js");
const DTS = path.join(ROOT, "application_layer/app_kit/js/galaxia.d.ts");
const SYSTEM_DTS = path.join(ROOT, "application_layer/app_kit/js/galaxia-system.d.ts");
const PAGE = path.resolve(import.meta.dirname, "../src/features/apps/galaxia-calls.gen.ts");
const BEGIN =
  "  // ---- generated from galaxia_app's definition by frontend/compositor/scripts/gen-kit.mjs (`pnpm gen:kit`): not edited by hand";
const END = "  // ---- end of what is generated";

/** How a panel registers each of its handlers (the definition's handlers whose `where` is "panel"): the part and name
 * it is registered by, and the parameter it is registered for (a tool's name, an intent's kind), if any. A panel handler
 * not here is an error: the kit would have no way to register it. */
export const REGISTER = {
  panel_tool: { as: "tools.handle", key: "tool" },
  intent: { as: "intents.on", key: "kind" },
  link: { as: "links.on_open", key: null },
  notice_opened: { as: "notices.on_open", key: null },
  settings_changed: { as: "settings.on_change", key: null },
};

/** What the kit adds of its own (galaxia.js's "THE KIT'S OWN"), declared beside the definition's: on the object, and
 * in a part. */
const OWN_TOP = [
  `/** Its backend's /api/<path> for this instance: its JSON answer (null for none). \`body\` is sent as JSON (POST, unless \`method\` says) -- a Blob, ArrayBuffer or typed array as it is, for a raw route; a non-2xx answer rejects with a GalaxiaError: the backend's {"error": kind, "message"}. 1.2 */
request<T = unknown>(path: string, body?: unknown, options?: GalaxiaRequestOptions): Promise<T>;`,
  `/** Its backend's Response.stream: each frame {head, data} as it comes, over an HTTP connection of its own. 1.2 */
stream(path: string, query?: Record<string, string | number | boolean>): GalaxiaStream<GalaxiaFrame>;`,
  `/** The URL of its backend's /api/<path> for this instance, as galaxia.request asks it: for what the page loads by itself (an <img src>, a link to download, a video), which names no panel. 1.2 */
url(path: string, query?: Record<string, string | number | boolean | null | undefined>): string;`,
  `/** Whether this dashboard serves the call \`name\` here: named as this object has it ("agents.interrupt", "ui.nativePlace") or as the definition does ("ui.native_place"). 1.2 */
has(name: string): boolean;`,
  `/** In a popup's own page (galaxia.ui.popup), what it is and the panel that opened it, at the other end of their port; null in a panel. 1.3 */
readonly popup: GalaxiaPopupSelf | null;`,
];
const OWN_PART = {
  agents: [
    `/** \`text\` in the context of the agent \`channel\`, or of each attached one: a context_stream from \`source\` (the app's label), at \`timestamp\` (now), its \`id\` one told again is stored once by. 1.2 */
tell(text: string, options?: { channel?: string; source?: string; author?: string; timestamp?: number; id?: string }): Promise<void>;`,
  ],
  events: [
    `/** fn(event) for each event of \`types\`, those after \`after\` first (0: every one), then each as it is stored -- subscribed again as the panel's connection opens again. 1.2 */
on(types: string[], fn: (event: GalaxiaEvent) => void, options?: { channel?: string; after?: number }): GalaxiaFollower;`,
  ],
};

/** The definition's calls whose member the kit makes itself (galaxia.js's "Popups"), declared so in place of what the
 * definition's types alone say. */
const OWN_CALLS = {
  "ui.popup": `/** One of the manifest's [panel] popups opened: the app's own page in a second frame, placed outside the panel above or below \`anchor\` (the panel's own coordinates; the whole panel, none given) where there is room, its width and height within the ranges given -- closed on Esc, on a press away from it and its anchor, or (close "hover") once the pointer has left both a moment. Its handle talks to it over a port of their own. 1.3 */
popup(name: string, options?: GalaxiaPopupOptions): Promise<GalaxiaPopup>;`,
};

export const camel = (s) => s.replace(/_([a-z])/g, (_, c) => c.toUpperCase());

/** The Python to run the definition with: AG_PYTHON; else the repository's environment, .venv/bin/python at the root
 * of this checkout, or of the repository's main checkout when this is a worktree of it; else python3. */
export function python() {
  if (process.env.AG_PYTHON) return process.env.AG_PYTHON;
  const roots = [ROOT];
  try {
    const common = execFileSync("git", ["rev-parse", "--git-common-dir"], {
      cwd: ROOT,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
    }).trim();
    roots.push(path.dirname(path.resolve(ROOT, common))); // (the main checkout, its .git's folder)
  } catch {
    // not a git checkout: its own root alone
  }
  for (const root of roots) {
    const found = path.join(root, ".venv", "bin", "python");
    if (fs.existsSync(found)) return found;
  }
  return "python3";
}

/** Nothing, if `py` can read an app's manifest (tomllib: Python 3.11 or later); else the run ended, saying why. */
function usable(py) {
  try {
    execFileSync(py, ["-c", "import tomllib"], { stdio: ["ignore", "ignore", "pipe"] });
  } catch (e) {
    const missing = e.code === "ENOENT";
    const said = String(e.stderr || e.message)
      .trim()
      .split("\n");
    const why = missing ? "not found" : said[said.length - 1];
    const version = missing ? "" : versionOf(py);
    console.error(
      `gen-kit: ${py}${version ? ` (Python ${version})` : ""} can't run galaxia_app's definition: ${why}. ` +
        "It needs Python 3.11 or later (tomllib): set AG_PYTHON to one, or make the repository's .venv.",
    );
    process.exit(1);
  }
}
function versionOf(py) {
  try {
    return execFileSync(py, ["-c", "import sys; print(sys.version.split()[0])"], { encoding: "utf8" }).trim();
  } catch {
    return "";
  }
}

/** The definition's public contract as JSON Schema (galaxia_app's `schema`); `system`: its system tier's instead. */
export function definition(system = false) {
  const lib = path.join(ROOT, "application_layer", "galaxia_app");
  const env = { ...process.env, PYTHONPATH: [lib, process.env.PYTHONPATH].filter(Boolean).join(path.delimiter) };
  const py = python();
  usable(py);
  const out = execFileSync(py, ["-m", "galaxia_app.schema", ...(system ? ["--system"] : [])], {
    cwd: ROOT,
    env,
    encoding: "utf8",
  });
  return JSON.parse(out);
}

/** A call's or handler's parameters, in the definition's order, each optional one ending in "?". */
const paramsOf = (given) => Object.keys(given.properties).map((p) => (given.required.includes(p) ? p : `${p}?`));

/** What the kit and the page take of the definition: the calls a panel makes (where "both" or "panel"), the handlers it
 * registers (where "panel"). */
export function panelSide(def) {
  const calls = {};
  for (const [name, c] of Object.entries(def.calls)) {
    if (c.where === "backend") continue;
    calls[name] = { where: c.where, params: paramsOf(c.params), capability: c.capability, stream: c.stream };
  }
  const handlers = {};
  for (const [name, h] of Object.entries(def.handlers)) {
    if (h.where !== "panel" && h.where !== "both") continue;
    const reg = REGISTER[name];
    if (!reg) throw new Error(`handler ${name}: the panel answers it, but gen-kit.mjs's REGISTER says nothing of how`);
    const params = paramsOf(h.params);
    if (reg.key && !params.includes(reg.key)) throw new Error(`handler ${name}: no parameter ${reg.key}`);
    handlers[name] = { as: reg.as, key: reg.key, params, answers: !!h.returns.type && h.returns.type !== "null" };
  }
  return { protocol: def.protocol, calls, handlers };
}

// ---------------------------------------------------------------- the kit's part

function kitBlock(side, system) {
  const q = JSON.stringify;
  const lines = [
    BEGIN,
    `  const PROTOCOL = ${q(side.protocol)};`,
    '  // each call a panel makes: [where, its parameters in order ("?": optional), answered by a stream]',
    "  const CALLS = {",
    ...Object.entries(side.calls).map(([n, c]) => `    ${q(n)}: [${q(c.where)}, ${q(c.params)}, ${c.stream}],`),
    "  };",
    "  // each handler a panel registers: [what registers it, the parameter it is registered for, its parameters,",
    "  // whether it answers]",
    "  const HANDLERS = {",
    ...Object.entries(side.handlers).map(
      ([n, h]) => `    ${n}: [${q(h.as)}, ${q(h.key)}, ${q(h.params)}, ${h.answers}],`,
    ),
    "  };",
    "  // the system tier's calls (galaxia.system.<part>), Galaxia's own apps' alone: as CALLS",
    "  const SYSTEM = {",
    ...Object.entries(system.calls).map(([n, c]) => `    ${q(n)}: [${q(c.where)}, ${q(c.params)}, ${c.stream}],`),
    "  };",
    END,
  ];
  return lines.join("\n");
}

function withBlock(text, block) {
  const a = text.indexOf(BEGIN),
    b = text.indexOf(END);
  if (a < 0 || b < a) throw new Error(`${path.relative(ROOT, KIT)}: its "generated" lines are missing`);
  return text.slice(0, a) + block + text.slice(b + END.length);
}

// ---------------------------------------------------------------- the declarations

const ts = (schema) => {
  if (!schema || !schema.type) return "unknown";
  if (schema.contentEncoding === "raw") return "Uint8Array";
  return (
    {
      string: "string",
      integer: "number",
      number: "number",
      boolean: "boolean",
      object: "JSONObject",
      array: "unknown[]",
      null: "void",
    }[schema.type] || "unknown"
  );
};

function signature(name, c) {
  const props = c.params.properties;
  const required = c.params.required;
  const optional = Object.keys(props).filter((p) => !required.includes(p));
  const args = required.map((p) => `${p}: ${ts(props[p])}`);
  const opts = optional.length ? `{ ${optional.map((p) => `${p}?: ${ts(props[p])}`).join("; ")} }` : null;
  const item = ts(c.returns) === "void" ? "unknown" : ts(c.returns);
  const what = camel(name.split(".")[1]);
  const doc = c.doc
    ? `/** ${c.doc}${c.capability ? ` (capability \`${c.capability}\`)` : ""} */\n`
    : c.capability
      ? `/** (capability \`${c.capability}\`) */\n`
      : "";
  if (!c.stream)
    return `${doc}${what}(${[...args, ...(opts ? [`options?: ${opts}`] : [])].join(", ")}): Promise<${ts(c.returns)}>;`;
  const each = `each?: (item: ${item}) => void`;
  const out = [
    `${doc}${what}(${[...args, ...(opts ? [`options?: ${opts}`] : []), each].join(", ")}): GalaxiaStream<${item}>;`,
  ];
  if (opts) out.push(`${what}(${[...args, `each: (item: ${item}) => void`].join(", ")}): GalaxiaStream<${item}>;`);
  return out.join("\n");
}

function registration(name, h, schema) {
  const props = schema.params.properties;
  const given = h.params.map((p) => p.replace(/\?$/, "")).filter((p) => p !== h.key);
  const fnArgs = given.map((p) => `${p}${h.params.includes(`${p}?`) ? "?" : ""}: ${ts(props[p])}`).join(", ");
  const result = h.answers ? `${ts(schema.returns)} | string | Promise<${ts(schema.returns)} | string>` : "unknown";
  const what = camel(h.as.split(".")[1]);
  const doc = schema.doc
    ? `/** The panel's handler \`${name}\`: ${schema.doc} */\n`
    : `/** The panel's handler \`${name}\`. */\n`;
  const key = h.key ? `${h.key}: ${ts(props[h.key])}, ` : "";
  return `${doc}${what}(${key}fn: (${fnArgs}) => ${result}): void;`;
}

async function declarations(def, side) {
  const parts = {};
  for (const [name, c] of Object.entries(def.calls)) {
    if (!side.calls[name]) continue;
    const part = name.split(".")[0];
    (parts[part] ||= []).push(OWN_CALLS[name] || signature(name, c));
  }
  for (const [name, h] of Object.entries(side.handlers))
    (parts[h.as.split(".")[0]] ||= []).push(registration(name, h, def.handlers[name]));
  for (const [part, members] of Object.entries(OWN_PART)) (parts[part] ||= []).push(...members);
  const head = `// The panel's \`galaxia\` object (application_layer/app_kit/js/galaxia.js, served to every panel at /_galaxia/galaxia.js), generated
// from galaxia_app's definition (application_layer/galaxia_app/galaxia_app/definition.py) by frontend/compositor/scripts/gen-kit.mjs:
// \`pnpm gen:kit\` writes it again, and \`pnpm check:kit\` fails when it is stale. Not edited by hand.
//
// The calls are the backend's \`galaxia.at(instance)\`'s, with the same names -- camelCase where the definition has
// snake_case -- bound to the instance the panel shows; \`ui\` is the panel's alone. A call's required parameters are its
// arguments, in order; its optional ones an object after them, by name. A call answered by a stream returns a
// GalaxiaStream: \`for await\` its items, or \`.on(fn)\` (a function as its last argument is the same), and \`.close()\`.
`;
  const body = `${head}
/** Protocol ${side.protocol}: within a major version only additions. */
export type GalaxiaProtocol = ${JSON.stringify(side.protocol)};
export type JSONObject = Record<string, unknown>;

/** A call's answer that comes as a stream of items, until either side ends it. */
export interface GalaxiaStream<T> extends AsyncIterable<T> {
  /** Each item, as it comes, given to \`fn\` too. */
  on(fn: (item: T) => void): GalaxiaStream<T>;
  /** Ended from the panel's side. */
  close(): void;
  /** Settled once it has ended, either side ending it; with why the page ended it, if it failed. */
  readonly done: Promise<Error | null>;
}

/** The instance a panel shows, which its calls are bound to. */
export interface GalaxiaInstance {
  app: string;
  label: string;
  group: string;
  id: string;
  title: string;
  folder: string | null;
}

/** A call's failure: its \`kind\` ("refused", "busy", "not_found", "invalid", "gone", or another), and, a request's, its HTTP status. */
export interface GalaxiaError extends Error {
  kind: string;
  status?: number;
}

/** galaxia.request's options: its method (POST with a body, else GET), its query, and whether it outlives the page (a last save as the panel goes). */
export interface GalaxiaRequestOptions {
  method?: string;
  query?: Record<string, string | number | boolean | null | undefined>;
  keepalive?: boolean;
  headers?: Record<string, string>;
}

/** One frame of a backend's Response.stream: its head (JSON) and its data (bytes, or none). */
export interface GalaxiaFrame {
  head: JSONObject;
  data: Uint8Array | null;
}

/** An event as the group's log has it (events.read, events.subscribe, events.on). */
export interface GalaxiaEvent {
  row_id: number;
  type: string;
  payload: JSONObject;
  text?: string | null;
  at?: number;
  properties?: JSONObject;
  [more: string]: unknown;
}

/** What galaxia.events.on returns: its place (the last row given), and close() to stop. */
export interface GalaxiaFollower {
  readonly position: number;
  close(): void;
}

/** A rect in the panel's own coordinates (CSS pixels from its frame's top left). */
export interface GalaxiaRect {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** galaxia.ui.popup's options: what it hangs from (the whole panel, none given), the side it goes ("below" unless there is more room above, or "above"), its width and height (a number, or [least, most]: its height as tall as its page within them), and what closes it besides Esc and a press away ("hover": the pointer off it and its anchor a moment). */
export interface GalaxiaPopupOptions {
  anchor?: GalaxiaRect;
  place?: "below" | "above";
  width?: number | [number, number];
  height?: number | [number, number];
  close?: "press" | "hover";
}

/** Where a popup is placed: the side of its anchor, its size. */
export interface GalaxiaPopupPlace {
  side: "above" | "below";
  w: number;
  h: number;
}

/** A popup the panel opened (galaxia.ui.popup). Why it closed: "esc", "away" (a press away), "hover" (the pointer off it), "closed" (either side, or another popup opened), "gone" (its panel minimized or closed, its page gone). */
export interface GalaxiaPopup {
  readonly name: string;
  readonly side: "above" | "below";
  readonly closed: boolean;
  /** Settled once it has closed, with why. */
  readonly done: Promise<string>;
  /** A message to the popup's page (its galaxia.popup.onMessage), over their port: the page carries nothing. */
  post(message: unknown): void;
  /** Each message from the popup's page; those before the first fn, held for it. */
  onMessage(fn: (message: unknown) => void): GalaxiaPopup;
  onPlace(fn: (place: GalaxiaPopupPlace) => void): GalaxiaPopup;
  onClose(fn: (why: string) => void): GalaxiaPopup;
  close(): void;
}

/** In a popup's own page: its name, and the panel that opened it, at the other end of their port. */
export interface GalaxiaPopupSelf {
  readonly name: string;
  /** A message to the panel that opened it (its handle's onMessage). */
  post(message: unknown): void;
  /** Each message from that panel; those before the first fn, held for it. */
  onMessage(fn: (message: unknown) => void): GalaxiaPopupSelf;
  /** It closes itself. */
  close(): void;
}

/** The panel's \`galaxia\` object: \`await Galaxia.connect()\`. */
export interface Galaxia {
  readonly protocol: GalaxiaProtocol;
  readonly instance: GalaxiaInstance;
${OWN_TOP.map((m) => m.replace(/^/gm, "  ")).join("\n")}
${Object.entries(parts)
  .map(([part, members]) => `  readonly ${part}: {\n${members.map((m) => m.replace(/^/gm, "    ")).join("\n")}\n  };`)
  .join("\n")}
}

/** \`window.Galaxia\`, which /_galaxia/galaxia.js sets. */
export interface GalaxiaGlobal {
  /** The panel connected to the page around it: its object, bound to the instance it shows. */
  connect(): Promise<Galaxia>;
}
`;
  const options = { ...(await prettier.resolveConfig(DTS)), filepath: DTS, printWidth: 120 };
  return prettier.format(body, options);
}

/** The system tier's declarations (galaxia-system.d.ts): `galaxia.system`, for a panel of an app of Galaxia's own. */
async function systemDeclarations(def, side) {
  const parts = {};
  for (const [name, c] of Object.entries(def.calls)) {
    if (!side.calls[name]) continue;
    (parts[name.split(".")[0]] ||= []).push(signature(name, c));
  }
  const members = Object.entries(parts)
    .map(([part, ms]) => `  readonly ${part}: {\n${ms.map((m) => m.replace(/^/gm, "    ")).join("\n")}\n  };`)
    .join("\n");
  const body = `// Galaxia's system tier, as the panel's \`galaxia.system\` has it (application_layer/app_kit/js/galaxia.js), generated
// from galaxia_app's definition (definition.py's SYSTEM) by frontend/compositor/scripts/gen-kit.mjs: \`pnpm gen:kit\` writes it
// again, and \`pnpm check:kit\` fails when it is stale. Not edited by hand.
//
// What only Galaxia's own apps -- first party: shipped with it, in application_layer/apps/ -- may call: versioned with
// Galaxia itself, no promise kept to any other app, free to change in any commit; any other app is refused each call,
// whatever its manifest asks. Declared apart from galaxia.d.ts, so that no other app's types show them. A system call
// named as a public one (agents.send) is the system tier's when such an app makes it: its own parameters, its reach.

import type { Galaxia, GalaxiaStream, JSONObject } from "./galaxia";

/** The system tier's calls, bound to the panel's instance, part by part: \`galaxia.system\`. */
export interface GalaxiaSystem {
${members}
}

/** The panel's object for an app of Galaxia's own: \`galaxia.system\` too (\`galaxia.has("system.agents.view")\`). */
export interface GalaxiaFirstParty extends Galaxia {
  readonly system: GalaxiaSystem;
}
`;
  const options = { ...(await prettier.resolveConfig(SYSTEM_DTS)), filepath: SYSTEM_DTS, printWidth: 120 };
  return prettier.format(body, options);
}

// ---------------------------------------------------------------- the page's list

async function pageList(side) {
  const body = `// The calls a panel makes and the handlers it registers, as the page answers them (features/apps/calls.ts), generated
// from galaxia_app's definition by scripts/gen-kit.mjs: \`pnpm gen:kit\` writes it again, and \`pnpm check:kit\` fails
// when it is stale. Not edited by hand.

export interface CallDef {
  where: "both" | "panel";
  /** its parameters, in order: "?" ends an optional one */
  params: readonly string[];
  /** the manifest's capability it needs, if any */
  capability: string | null;
  /** answered by a stream of items */
  stream: boolean;
}
export interface HandlerDef {
  as: string;
  key: string | null;
  params: readonly string[];
  answers: boolean;
}

export const PROTOCOL = ${JSON.stringify(side.protocol)};
export const CALLS: Readonly<Record<string, CallDef>> = ${JSON.stringify(side.calls)};
export const HANDLERS: Readonly<Record<string, HandlerDef>> = ${JSON.stringify(side.handlers)};
`;
  const options = { ...(await prettier.resolveConfig(PAGE)), filepath: PAGE };
  return prettier.format(body, options);
}

// ----------------------------------------------------------------

export async function generated() {
  const def = definition();
  const side = panelSide(def);
  const sys = definition(true);
  const sysSide = panelSide({ ...sys, handlers: {} });
  return [
    [KIT, withBlock(fs.readFileSync(KIT, "utf8"), kitBlock(side, sysSide))],
    [DTS, await declarations(def, side)],
    [SYSTEM_DTS, await systemDeclarations(sys, sysSide)],
    [PAGE, await pageList(side)],
  ];
}

if (import.meta.url === `file://${process.argv[1]}`) {
  const files = await generated();
  if (process.argv.includes("--check")) {
    const stale = files.filter(([f, text]) => !fs.existsSync(f) || fs.readFileSync(f, "utf8") !== text);
    for (const [f] of stale)
      console.error(
        `${path.relative(process.cwd(), f)} is not what galaxia_app's definition makes: run \`pnpm gen:kit\``,
      );
    if (stale.length) process.exit(1);
  } else {
    for (const [f, text] of files) fs.writeFileSync(f, text);
  }
}
