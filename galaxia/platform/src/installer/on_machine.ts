// An app placed on another machine (DESIGN.md, step 23, 7; `apps.place`): its folder copied to its place there
// (protocols/machines.ts's `appFolderOn`: <its Galaxia folder there>/apps/<app>), what was there before replaced once
// the copy is whole, and Galaxia's SDK beside it (.galaxia/sdk: galaxia_app and galaxia_interface, the standard
// library alone) -- the environment an app's backend there runs in, on that machine's Python 3. Each copy a job of that
// machine's supervisor's: a tar of it made here, its bytes counted, given to `head -c <n> | tar -x` there over the
// supervisor's `stream`. (An app needing more than the SDK -- its own packages -- is not made an environment there yet.)
import { spawn } from "node:child_process";
import { randomBytes } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { AppError } from "../protocols/dispatch.ts";
import { appFolderOn, SDK_THERE } from "../protocols/machines.ts";
import type { SupervisorCalls } from "../protocols/services.ts";

/** seconds a copy has to be unpacked there */
export const UNPACK_WAIT = 120;
/** what of an app's folder stays here: its environment, its packages, its history */
export const LEFT = ["./.venv", "./node_modules", "./.git", "./__pycache__"];

/** A tar of `args` (tar -c's: -C folders and what of each), made here -> its bytes. */
function tarOf(args: string[]): Promise<Buffer> {
  return new Promise((resolve, reject) => {
    const tar = spawn("tar", ["-c", ...args], { stdio: ["ignore", "pipe", "pipe"] });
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
 * its supervisor `sup` (module doc); `sdk`, the folders of Galaxia's SDK here (galaxia_app, galaxia_interface) ->
 * {app, machine, folder}: where it is there. */
export async function placeOn(o: {
  app: string;
  folder: string;
  sdk: string[];
  machine: string;
  there: string;
  sup: SupervisorCalls;
}): Promise<{ app: string; machine: string; folder: string }> {
  const dest = appFolderOn(o.there, o.app);
  const own = await tarOf(["-C", o.folder, ...LEFT.flatMap((x) => [`--exclude=${x}`]), "."]);
  await unpackThere(
    o.sup,
    'rm -rf "$1.new" && mkdir -p "$1.new" && head -c "$2" | tar -x -C "$1.new" && rm -rf "$1" && mv "$1.new" "$1"',
    dest,
    own,
  );
  const sdk = await tarOf(o.sdk.flatMap((p) => ["-C", path.dirname(p), path.basename(p)]));
  await unpackThere(o.sup, 'mkdir -p "$1" && head -c "$2" | tar -x -C "$1"', `${dest}/${SDK_THERE}`, sdk);
  return { app: o.app, machine: o.machine, folder: dest };
}

/** The folders of Galaxia's SDK in a checkout whose application_layer/sdk is `sdk`: galaxia_app, and the
 * galaxia_interface it reads (none: neither there). */
export function sdkFolders(sdk: string | null): string[] {
  if (!sdk) return [];
  const got = [path.join(sdk, "galaxia_app"), path.join(path.dirname(sdk), "interface", "galaxia_interface")];
  return got.filter((p) => fs.existsSync(p));
}
