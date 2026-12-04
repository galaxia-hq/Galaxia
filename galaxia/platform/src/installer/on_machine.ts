// An app placed on another machine (DESIGN.md, step 23, 7; `apps.place`): its folder copied to its place there
// (interfaces/machines.ts's `appFolderOn`: <its Galaxia folder there>/apps/<app>), what was there before replaced once
// the copy is whole -- but its backend's log there (`log`, apps/backends/on_machine.ts's), kept -- and Galaxia's SDK beside it (.galaxia/sdk: galaxia_app and galaxia_interface, the standard
// library alone, galaxia_interface with its own copy of the contract as data, data/, which in a checkout is
// galaxia/platform/protocols/; and the supervisor's Python client, galaxia/core/clients/supervisor.py, which stands
// alone: the executor starts its commands as its machine's supervisor's processes) -- the environment an app's backend
// there runs in, on that machine's Python 3. Each copy a job of that machine's supervisor's: a tar of it made here
// (with no AppleDouble `._` files of a Mac's extended attributes), its bytes counted, given to `head -c <n> | tar -x`
// there over the supervisor's `stream`. (An app needing more than the SDK -- its own packages -- is not made an
// environment there yet.)
import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { AppError } from "../interfaces/dispatch.ts";
import { appFolderOn, SDK_THERE } from "../interfaces/machines.ts";
import type { SupervisorCalls } from "../interfaces/services.ts";

/** seconds a copy has to be unpacked there */
export const UNPACK_WAIT = 120;
/** what of an app's folder stays here: its environment, its packages, its history */
export const LEFT = ["./.venv", "./node_modules", "./.git", "./__pycache__"];

/** Galaxia's own files, besides the SDK, that an app there may import, by their paths from the checkout's root: the
 * supervisor's Python client (the executor's commands are its machine's supervisor's processes). It stands alone; the
 * packages above it are namespace packages there. */
export const SDK_FILES = ["galaxia/core/clients/supervisor.py"];

/** A tar of `args` (tar -c's: -C folders and what of each), made here -> its bytes. COPYFILE_DISABLE: a Mac's tar
 * puts no `._<name>` file of each file's extended attributes in it (another tar ignores the variable). */
export function tarOf(args: string[]): Promise<Buffer> {
  return new Promise((resolve, reject) => {
    const tar = spawn("tar", ["-c", ...args], {
      stdio: ["ignore", "pipe", "pipe"],
      env: { ...process.env, COPYFILE_DISABLE: "1" },
    });
    const out: Buffer[] = [];
    let err = "";
    tar.stdout.on("data", (b: Buffer) => out.push(b));
    tar.stderr.on("data", (b: Buffer) => (err += b.toString("utf8")));
    tar.on("error", reject);
    tar.on("close", (code) =>
      code === 0 ? resolve(Buffer.concat(out)) : reject(new AppError(`tar: ${err.trim() || `exit ${code}`}`, 500)),
    );
  });
}

/** `bytes` (a tar) unpacked at `dest` on the machine of `sup`, by a job of its own there (`shell` its sh script: $1
 * dest, $2 the bytes' count). AppError: it could not be. */
async function unpackThere(sup: SupervisorCalls, shell: string, dest: string, bytes: Buffer): Promise<void> {
  const name = `place-${randomBytes(6).toString("hex")}`;
  await sup.start({
    name,
    argv: ["/bin/sh", "-c", shell, "galaxia-place", dest, String(bytes.length)],
    env: { PATH: "/usr/local/bin:/usr/bin:/bin" },
    cwd: "/",
    output: "stream",
    restart: "never",
  });
  try {
    const [stream] = await sup.stream(name);
    stream.on("error", () => undefined);
    stream.end(bytes);
    const code = await sup.wait(name, UNPACK_WAIT);
    if (code !== 0) throw new AppError(`unpacked at ${dest}: ${code === null ? "not in time" : `exit ${code}`}`, 502);
  } finally {
    await sup.stop(name).catch(() => undefined);
    await sup.collect(name).catch(() => null);
  }
}

/** App `app` (its folder here: `folder`) placed on machine `machine`, whose Galaxia folder there is `there`, through
 * its supervisor `sup` (module doc); `sdk`, the folders of Galaxia's SDK here (galaxia_app, galaxia_interface);
 * `files`, Galaxia's own files beside it (sdkFiles: `paths` from the checkout's `root`, kept at those paths there);
 * `protocols`, the contract as data, galaxia_interface's data/ there, where its folder here has none (sdkFolders) ->
 * {app, machine, folder}: where it is there. */
export async function placeOn(o: {
  app: string;
  folder: string;
  sdk: string[];
  files?: { root: string; paths: string[] } | null;
  protocols?: string | null;
  machine: string;
  there: string;
  sup: SupervisorCalls;
}): Promise<{ app: string; machine: string; folder: string }> {
  const dest = appFolderOn(o.there, o.app);
  const own = await tarOf(["-C", o.folder, ...LEFT.flatMap((x) => [`--exclude=${x}`]), "."]);
  await unpackThere(
    o.sup,
    'rm -rf "$1.new" && mkdir -p "$1.new" && head -c "$2" | tar -x -C "$1.new" && ' +
      '{ [ -e "$1.new/log" ] || [ ! -e "$1/log" ] || mv "$1/log" "$1.new/log"; } && rm -rf "$1" && mv "$1.new" "$1"',
    dest,
    own,
  );
  const sdk = await tarOf([
    ...o.sdk.flatMap((p) => ["-C", path.dirname(p), path.basename(p)]),
    ...(o.files && o.files.paths.length ? ["-C", o.files.root, ...o.files.paths] : []),
  ]);
  await unpackThere(o.sup, 'mkdir -p "$1" && head -c "$2" | tar -x -C "$1"', `${dest}/${SDK_THERE}`, sdk);
  if (o.protocols) {
    const data = await tarOf(["-C", o.protocols, "."]);
    await unpackThere(
      o.sup,
      'mkdir -p "$1" && head -c "$2" | tar -x -C "$1"',
      `${dest}/${SDK_THERE}/galaxia_interface/data`,
      data,
    );
  }
  return { app: o.app, machine: o.machine, folder: dest };
}

/** The folders of Galaxia's SDK in a checkout whose galaxia/sdk is `sdk`: galaxia_app, and the galaxia_interface it
 * reads, beside it (none: neither there). */
export function sdkFolders(sdk: string | null): string[] {
  if (!sdk) return [];
  const got = [path.join(sdk, "galaxia_app"), path.join(sdk, "galaxia_interface")];
  return got.filter((p) => fs.existsSync(p));
}

/** Galaxia's own files that go beside the SDK (SDK_FILES), in a checkout whose galaxia/sdk is `sdk`: its root and
 * those of them there (null: none). */
export function sdkFiles(sdk: string | null): { root: string; paths: string[] } | null {
  if (!sdk) return null;
  const root = path.dirname(path.dirname(sdk));
  const paths = SDK_FILES.filter((p) => fs.existsSync(path.join(root, ...p.split("/"))));
  return paths.length ? { root, paths } : null;
}

/** The contract as data galaxia_interface reads, in a checkout whose galaxia/sdk is `sdk`, where it has no copy of its
 * own: galaxia/platform/protocols (null: it has one, or neither is there). */
export function sdkProtocols(sdk: string | null): string | null {
  if (!sdk || fs.existsSync(path.join(sdk, "galaxia_interface", "data", "definition.json"))) return null;
  const protocols = path.join(path.dirname(sdk), "platform", "protocols");
  return fs.existsSync(path.join(protocols, "definition.json")) ? protocols : null;
}
