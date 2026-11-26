// An app's manifest (app.toml) as the fake Galaxia reads it (testing.ts): what it may call -- its name and label, its
// capabilities, its event types -- its tools, its settings with their defaults, and its folder; and whether it is first
// party, as the dashboard finds one for a test (its folder in one GALAXIA_FIRST_PARTY_APPS names). Not the manifest's
// whole check: the interface's manifest.py is that, at install; the conformance check and the dashboard read it so.
import type { CheckedManifest } from "@galaxia/protocol";
import fs from "node:fs";
import path from "node:path";
import { parse } from "smol-toml";
import { Invalid } from "./errors.ts";

/** Where a test's first party apps' folders are, os.pathsep apart. */
export const FIRST_PARTY_ENV = "GALAXIA_FIRST_PARTY_APPS";

export interface ManifestTool {
  name: string;
  handled_by: "backend" | "panel";
  input_schema: Record<string, unknown>;
}

export interface ManifestSetting {
  name: string;
  type: "string" | "path" | "boolean" | "choice";
  default: string | boolean;
  choices: string[];
}

export interface Manifest extends CheckedManifest {
  label: string;
  folder: string | null;
  tools: ManifestTool[];
  settings: ManifestSetting[];
}

/** A manifest from app.toml's data (its defaults applied), read from `folder` if given. */
export function manifestOf(data: Record<string, unknown>, folder: string | null = null): Manifest {
  const name = String(data.name || "");
  if (!/^[a-z][a-z0-9_]*$/.test(name))
    throw new Invalid(`name: lower case letters, digits and _, not ${JSON.stringify(name)}`);
  const list = (v: unknown) => (Array.isArray(v) ? (v as Record<string, unknown>[]) : []);
  let tools = list(data.tools);
  if (typeof data.tools_file === "string" && folder)
    tools = [...tools, ...list(JSON.parse(fs.readFileSync(path.join(folder, data.tools_file), "utf8")))];
  return {
    name,
    label: String(data.label || name),
    folder,
    capabilities: { ...((data.capabilities as Record<string, unknown>) || {}) },
    events: list(data.events).map((e) => ({ name: String(e.name) })),
    tools: tools.map((t) => ({
      name: String(t.name),
      handled_by: t.handled_by === "panel" ? "panel" : "backend",
      input_schema: (t.input_schema as Record<string, unknown>) || { type: "object", properties: {} },
    })),
    settings: list(data.settings).map((s) => {
      const type = (
        ["string", "path", "boolean", "choice"].includes(String(s.type)) ? s.type : "string"
      ) as ManifestSetting["type"];
      const choices = Array.isArray(s.choices) ? s.choices.map(String) : [];
      const fallback = type === "boolean" ? false : type === "choice" ? choices[0] || "" : "";
      return { name: String(s.name), type, choices, default: (s.default as string | boolean) ?? fallback };
    }),
  };
}

/** The app in `folder`, as its app.toml says. */
export function loadManifest(folder: string): Manifest {
  const file = path.join(folder, "app.toml");
  return manifestOf(parse(fs.readFileSync(file, "utf8")) as Record<string, unknown>, path.resolve(folder));
}

/** Whether `m` is first party: read from a folder directly in one GALAXIA_FIRST_PARTY_APPS names. */
export function firstParty(m: Manifest | null): boolean {
  if (!m?.folder) return false;
  const parent = path.dirname(fs.realpathSync(m.folder));
  const roots = (process.env[FIRST_PARTY_ENV] || "").split(path.delimiter).filter(Boolean);
  return roots.some((r) => {
    try {
      return fs.realpathSync(r) === parent;
    } catch {
      return false;
    }
  });
}

/** `value` as setting `s` takes it (its default for none). Invalid: one it does not take. */
export function settingValue(s: ManifestSetting, value: unknown): string | boolean {
  if (value === null || value === undefined) return s.default;
  if (s.type === "boolean") {
    if (typeof value !== "boolean") throw new Invalid(`${s.name}: true or false, not ${JSON.stringify(value)}`);
    return value;
  }
  if (typeof value !== "string") throw new Invalid(`${s.name}: text, not ${typeof value}`);
  if (s.type === "choice" && !s.choices.includes(value))
    throw new Invalid(`${s.name}: one of ${s.choices.join(", ")}, not ${JSON.stringify(value)}`);
  return value;
}
