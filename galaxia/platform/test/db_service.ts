// The platform tests' database service (DESIGN.md, step 38.3): galaxia.db is read and written through the home's
// database service (shared/store.ts's Opener), and the tests' homes are throwaway folders of the temporary folder with
// no services of their own -- so one service is started for the test run, serving every database under the temporary
// folder (galaxia/core/db/server.py's `main`, as the Python suite's tests/_suite_home/db.py starts one), and
// GALAXIA_DB_SOCKET names it for this process and every one it starts -- unless a suite's already does (the test
// runner's own, inherited by each test file's process). It ends with the process that started it.
//
// Imported by `pnpm test` before every test file (package.json's --import) and by the tests that make a store: `open`.
import { spawn } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { ENV, serviceOpener } from "../src/connections/services/db_client.ts";

const ROOT = path.resolve(import.meta.dirname, "..", "..", "..");
const VENV = path.join(ROOT, ".venv", "bin", "python");
const PYTHON = process.env.GALAXIA_TEST_PYTHON || (fs.existsSync(VENV) ? VENV : "python3");
const PREFIX = "galaxia-tests-db-";

async function answers(sock: string, ms: number): Promise<boolean> {
  const end = Date.now() + ms;
  for (;;) {
    const ok = await new Promise<boolean>((res) => {
      const s = net.createConnection(sock);
      s.on("connect", () => {
        s.destroy();
        res(true);
      });
      s.on("error", () => res(false));
    });
    if (ok) return true;
    if (Date.now() > end) return false;
    await new Promise((r) => setTimeout(r, 25));
  }
}

async function ensure(): Promise<string> {
  const named = (process.env[ENV] || "").trim();
  if (named && path.basename(path.dirname(named)).startsWith(PREFIX) && (await answers(named, 300))) return named;
  let folder = fs.mkdtempSync(path.join(os.tmpdir(), PREFIX));
  let sock = path.join(folder, "db.sock");
  if (Buffer.byteLength(sock) > 100) {
    fs.rmSync(folder, { recursive: true, force: true });
    folder = fs.mkdtempSync(path.join("/tmp", PREFIX));
    sock = path.join(folder, "db.sock");
  }
  const env: NodeJS.ProcessEnv = {};
  for (const [k, v] of Object.entries(process.env))
    if (!k.startsWith("GALAXIA_") && !k.startsWith("AG_") && k !== "PYTHONPATH") env[k] = v;
  env.PYTHONPATH = ROOT;
  const root = fs.realpathSync(os.tmpdir());
  const args = [
    "-P",
    "-m",
    "galaxia.core.db.server",
    "--root",
    root,
    "--socket",
    sock,
    "--parent",
    String(process.pid),
  ];
  const p = spawn(PYTHON, args, { cwd: ROOT, env, stdio: "ignore" });
  p.unref();
  process.on("exit", () => {
    try {
      p.kill("SIGTERM");
    } catch {
      // (gone already)
    }
    fs.rmSync(folder, { recursive: true, force: true });
  });
  if (!(await answers(sock, 15_000))) throw new Error(`tests: the database service did not start (${sock})`);
  process.env[ENV] = sock;
  return sock;
}

/** The suite's service's socket, once it answers. */
export const socket = await ensure();

/** The store's Opener for the tests' stores: sessions of the suite's service. */
export const open = serviceOpener;
