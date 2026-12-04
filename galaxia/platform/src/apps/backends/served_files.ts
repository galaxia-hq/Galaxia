// A file an app's backend answered its panel's request with (galaxia_app's Response.file_at), checked before the
// platform serves it from disk, ranges and all (galaxia_interface's capabilities.py's `served_file`;
// application_layer/server/apps/capabilities.py's and apps/process.py's `served`): the real path (its links followed)
// of the file a request's answer names ({path, root?}), if the app may serve it -- a regular file under one of the
// folders it is given: its data folder, the instance's folder, its own folder -- or, `root` named and the app asking
// `docs`, under `root`, as the shared files reach a file. "refused" (403): none of those, or not an absolute path;
// "not_found" (404): nothing there, or not a file. Its media type the app's, else guessed from its name.
import fs from "node:fs";
import path from "node:path";
import { CAPABILITIES_DATA, strRepr, type Manifest } from "@galaxia/protocol";
import { AppError } from "../../interfaces/dispatch.ts";
import { mediaTypeOf } from "../../shared/media_types.ts";

const realOf = (p: string): string => {
  // os.path.realpath: its links followed as far as they go, a missing tail kept as it is
  let at = path.resolve(p);
  const rest: string[] = [];
  for (;;) {
    try {
      return path.join(fs.realpathSync(at), ...rest.reverse());
    } catch {
      const up = path.dirname(at);
      if (up === at) return path.resolve(p);
      rest.push(path.basename(at));
      at = up;
    }
  }
};

function under(p: string, folder: string): boolean {
  const top = realOf(folder);
  return p === top || p.startsWith(top.endsWith(path.sep) ? top : top + path.sep);
}

/** The real path of the file `named` app `m` answered with, if it may serve it from `folders` (module doc). */
export function servedFile(m: Manifest, named: unknown, folders: readonly (string | null | undefined)[]): string {
  if (!named || typeof named !== "object" || Array.isArray(named))
    throw new AppError(`${m.name}: its answer named no file`, 502);
  const d = named as Record<string, unknown>;
  const p = d.path,
    root = d.root;
  if (typeof p !== "string" || !path.isAbsolute(p) || p.includes("\0"))
    throw new AppError(
      `${m.label}: a file is served by its absolute path, not ${strRepr(String(p ?? "None").slice(0, 200))}`,
      403,
    );
  const real = realOf(p);
  let allowed = folders.filter((f): f is string => !!f);
  if (root) {
    if (typeof root !== "string" || !path.isAbsolute(root))
      throw new AppError(
        `${m.label}: a file's root is an absolute path, not ${strRepr(String(root).slice(0, 200))}`,
        403,
      );
    if (!m.capabilities.docs)
      throw new AppError(
        `${p}: served under a root of the shared files, and ${m.label} does not ask for ${CAPABILITIES_DATA.capabilities.docs.says} (capabilities.docs)`,
        403,
      );
    allowed = [root];
  }
  if (!allowed.some((f) => under(real, f)))
    throw new AppError(
      `${p}: not a file ${m.label} may serve (its data folder, the instance's folder, its own folder${root ? ", or under the root it names" : ""})`,
      403,
    );
  let isFile: boolean;
  try {
    isFile = fs.statSync(real).isFile();
  } catch {
    isFile = false;
  }
  if (!isFile) throw new AppError(`${p}: no such file`, 404);
  return real;
}

/** A served file's media type and name (process.py's `served`): the app's own, else guessed from its name. */
export function servedAs(real: string, named: Record<string, unknown>): { mediaType: string; name: string } {
  const name = String(named.name || "") || path.basename(real);
  return { name, mediaType: String(named.type || "") || mediaTypeOf(name) || "application/octet-stream" };
}
