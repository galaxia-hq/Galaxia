// What Galaxia's server kept of Chat's before Chat had a backend -- <home>/galaxia/extracts/ (the History view's
// records) and <home>/galaxia/views/ (the reader's own chat views) -- COPIED into Chat's data folder, once: the first
// time the backend reads either (backend.ts), each its data folder does not have yet. Copied, never moved nor changed,
// as galaxia_home.py's copy of what actor-gatherer's dashboard kept is: the server's old routes, until they go, read
// their own. Then the mark, <data>/copied.json ({at, copied: [what]}), so that it is never done again, by any process.
// A copy that fails is said in the log, and tried again by the next process, the mark not written. A folder copied
// whole or not at all (a folder beside it, renamed): two processes copying at once, the first one's stays.
import fs from "node:fs";
import path from "node:path";

/** Galaxia's own folder of a home: <home>/galaxia/ (application_layer/installer's finding.OWN). */
export const OWN = "galaxia";
export const MARK = "copied.json";
/** What is copied: each folder of <home>/galaxia/, and the one of the data folder it becomes. */
export const COPIED: readonly (readonly [string, string])[] = [
  ["extracts", "records"],
  ["views", "views"],
];

const isDir = (p: string) => {
  try {
    return fs.statSync(p).isDirectory();
  } catch {
    return false;
  }
};

/** What home `home` kept copied into `data`, once (above) -> what was copied now ([]: nothing, or done before). */
export function copyOnce(home: string, data: string): string[] {
  const mark = path.join(data, MARK);
  if (fs.existsSync(mark)) return [];
  const own = path.join(home, OWN);
  const copied: string[] = [];
  try {
    fs.mkdirSync(data, { recursive: true });
    for (const [old, now] of COPIED) {
      const from = path.join(own, old),
        to = path.join(data, now);
      if (!isDir(from) || fs.existsSync(to)) continue;
      const part = `${to}.${process.pid}.tmp`;
      fs.rmSync(part, { recursive: true, force: true });
      fs.cpSync(from, part, { recursive: true, verbatimSymlinks: true });
      try {
        fs.renameSync(part, to);
      } catch (e) {
        fs.rmSync(part, { recursive: true, force: true });
        if (fs.existsSync(to)) continue; // another process's copy, first
        throw e;
      }
      copied.push(`${OWN}/${old}/`);
    }
    const part = `${mark}.${process.pid}.tmp`;
    fs.writeFileSync(part, JSON.stringify({ at: Date.now() / 1000, copied }, null, 1));
    fs.renameSync(part, mark);
  } catch (e) {
    console.error(`chat: what ${own} kept was not copied into ${data}: ${(e as Error)?.message ?? e}`);
    return [];
  }
  return copied;
}
