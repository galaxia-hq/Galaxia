// The platform's import rules (DESIGN.md, step 15, section 2, "The rules"), held over its sources (src/):
//   1. a part imports interfaces/, the shared modules and libraries -- never another part; main.ts alone imports parts
//   2. only connections/services/ imports the generated clients of agent_api.json and log.json (and utils/rpc's client.ts under them)
//   3. only connections/http/ imports node:http and ws; only apps/ and installer/ start processes (main.ts, the process's own
//      start, may run the page's build; files/, git's list of a folder's files for Go to file, as livedocs.py's
//      `file_list` asked it)
//   6. no part imports files/ or connections/mcp/ (rule 1 holds it: no part imports any other)
// interfaces/ and shared/ import no part either. A module's imports are read from its text: `import ... from "x"`,
// `export ... from "x"`, `import("x")`.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";

const SRC = path.resolve(import.meta.dirname, "../src");
export const PARTS = [
  "connections/http",
  "connections/dispatch",
  "connections/services",
  "apps",
  "relationships",
  "overview",
  "agents",
  "files",
  "connections/mcp",
  "connections/forwards",
  "installer",
  "machines",
];
const SHARED = ["interfaces", "shared", "testing"];

function modules(dir: string): string[] {
  const out: string[] = [];
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) out.push(...modules(p));
    else if (/\.(ts|mts|js|mjs)$/.test(e.name)) out.push(p);
  }
  return out;
}

/** The specifiers a module imports. */
export function importsOf(text: string): string[] {
  const out: string[] = [];
  const re =
    /(?:^|[\s;])(?:import|export)\s+(?:type\s+)?(?:[^"';]*?\sfrom\s+)?["']([^"']+)["']|import\(\s*["']([^"']+)["']\s*\)/gm;
  for (const m of text.matchAll(re)) out.push(m[1] ?? m[2]);
  return out;
}

/** The part or shared folder a path under src/ (split) is in: its first folder -- connections/' parts by their own
 * two (connections/http, ...) -- or null for a module at the top. */
function folderOf(rel: string[]): string | null {
  if (rel.length === 1) return null;
  return rel[0] === "connections" && rel.length > 2 ? `connections/${rel[1]}` : rel[0];
}

/** What a module is: "main", a part's name, a shared folder's, or "?" */
function placeOf(src: string, file: string): string {
  const rel = path.relative(src, file).split(path.sep);
  if (rel.length === 1) return rel[0] === "main.ts" ? "main" : "?";
  return folderOf(rel) as string;
}

/** Each import of the sources that breaks a rule: "<module>: <why>". */
export function broken(src = SRC): string[] {
  const out: string[] = [];
  for (const file of modules(src)) {
    const rel = path.relative(src, file);
    const at = placeOf(src, file);
    for (const spec of importsOf(fs.readFileSync(file, "utf8"))) {
      if (spec.startsWith(".")) {
        const target = path.resolve(path.dirname(file), spec);
        const inside = path.relative(src, target).split(path.sep);
        const to = !inside[0].startsWith("..") ? folderOf(inside) : null;
        if (to && PARTS.includes(to) && to !== at && at !== "main")
          out.push(`${rel}: imports ${spec} (${to}/ is another part's)`);
        if (/_client\.gen\.ts$/.test(spec) && at !== "connections/services")
          out.push(`${rel}: imports ${spec} (connections/services/ alone imports the generated clients)`);
        if (/utils\/rpc\/client\.ts$/.test(spec) && at !== "connections/services")
          out.push(`${rel}: imports ${spec} (connections/services/ alone talks to the layers below)`);
      }
      if (["node:http", "http", "node:https", "ws"].includes(spec) && at !== "connections/http")
        out.push(`${rel}: imports ${spec} (connections/http/ alone speaks HTTP and WebSockets)`);
      if (
        ["node:child_process", "child_process"].includes(spec) &&
        !["apps", "installer", "main", "files"].includes(at)
      )
        out.push(`${rel}: imports ${spec} (apps/ and installer/ alone start processes)`);
    }
    if (at === "?") out.push(`${rel}: a module outside the parts, interfaces/, shared/ and main.ts`);
    if (!PARTS.includes(at) && !SHARED.includes(at) && at !== "main" && at !== "?")
      out.push(`${rel}: in ${at}/, no part of the platform's`);
  }
  return out;
}

describe("the platform's import rules", () => {
  it("hold over its sources", () => {
    assert.deepEqual(broken(), []);
  });
  it("catch what each forbids", () => {
    const tmp = fs.mkdtempSync(path.join(fs.realpathSync(process.env.TMPDIR || "/tmp"), "gx-rules-"));
    try {
      const write = (rel: string, text: string) => {
        fs.mkdirSync(path.dirname(path.join(tmp, rel)), { recursive: true });
        fs.writeFileSync(path.join(tmp, rel), text);
      };
      write("connections/dispatch/a.ts", 'import { x } from "../http/b.ts";\nimport http from "node:http";\n');
      write(
        "connections/http/b.ts",
        'import type { C } from "../services/agent_service_client.gen.ts";\nimport { spawn } from "node:child_process";\n',
      );
      write(
        "connections/services/c.ts",
        'import { RpcClient } from "../../../../utils/rpc/client.ts";\nexport { x } from "../../shared/y.ts";\n',
      );
      write("shared/d.ts", 'const m = await import("../relationships/e.ts");\n');
      write("main.ts", 'import "./connections/http/b.ts";\nimport "./connections/dispatch/a.ts";\n');
      write("stray.ts", "");
      assert.deepEqual(broken(tmp).sort(), [
        "connections/dispatch/a.ts: imports ../http/b.ts (connections/http/ is another part's)",
        "connections/dispatch/a.ts: imports node:http (connections/http/ alone speaks HTTP and WebSockets)",
        "connections/http/b.ts: imports ../services/agent_service_client.gen.ts (connections/services/ alone imports the generated clients)",
        "connections/http/b.ts: imports ../services/agent_service_client.gen.ts (connections/services/ is another part's)",
        "connections/http/b.ts: imports node:child_process (apps/ and installer/ alone start processes)",
        "shared/d.ts: imports ../relationships/e.ts (relationships/ is another part's)",
        "stray.ts: a module outside the parts, interfaces/, shared/ and main.ts",
      ]);
    } finally {
      fs.rmSync(tmp, { recursive: true, force: true });
    }
  });
});
