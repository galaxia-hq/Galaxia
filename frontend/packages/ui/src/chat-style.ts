const layouts = ["bubbles", "transcript"] as const;
const fonts = ["system", "mono"] as const;
const densities = ["comfortable", "compact"] as const;
const tools = ["individual", "grouped"] as const;
const fields = ["model", "directory", "permissions", "shortcuts"] as const;
const colors = ["surface", "text", "muted", "rule", "prompt", "accent", "success", "error", "running"] as const;

type Color = (typeof colors)[number];
type FooterField = (typeof fields)[number];
type Palette = Partial<Record<Color, string>>;

export interface ChatStyle {
  version: 1;
  name: string;
  layout: (typeof layouts)[number];
  font?: (typeof fonts)[number];
  density?: (typeof densities)[number];
  prompt?: string;
  tools?: (typeof tools)[number];
  outputPreview?: number;
  turnDivider?: boolean;
  footer?: FooterField[];
  light?: Palette;
  dark?: Palette;
}

const galx: ChatStyle = { version: 1, name: "Galaxia", layout: "bubbles" };
const codex: ChatStyle = {
  version: 1,
  name: "Codex-inspired",
  layout: "transcript",
  font: "mono",
  density: "compact",
  prompt: "›",
  tools: "grouped",
  outputPreview: 3,
  turnDivider: true,
  footer: ["model", "directory", "permissions", "shortcuts"],
};

const claude: ChatStyle = {
  version: 1,
  name: "Claude Code–inspired",
  layout: "transcript",
  font: "mono",
  density: "comfortable",
  prompt: "❯",
  tools: "individual",
  outputPreview: 2,
  footer: ["permissions", "shortcuts"],
  light: { accent: "#a65030" },
  dark: { accent: "#e99572" },
};

export const chatStylePresets = ["Galaxia", "Claude Code–inspired", "Codex-inspired"] as const;

export function chatStyle(value: unknown): ChatStyle {
  if (value === "Claude Code–inspired") return claude;
  if (value === "Codex-inspired") return codex;
  if (value !== "Galaxia") {
    try {
      return readChatStyle(value);
    } catch {
      return galx;
    }
  }
  return galx;
}

function record(value: unknown, field: string): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error(`${field} must be an object.`);
  return value as Record<string, unknown>;
}

function knownKeys(value: Record<string, unknown>, keys: readonly string[], prefix = "") {
  for (const key of Object.keys(value)) if (!keys.includes(key)) throw new Error(`Unknown field ${prefix}${key}.`);
}

function choice<T extends string>(value: unknown, options: readonly T[], field: string): T {
  if (!options.includes(value as T)) throw new Error(`${field} must be one of ${options.join(", ")}.`);
  return value as T;
}

function shortText(value: unknown, max: number, field: string): string {
  if (typeof value !== "string" || !value.trim() || [...value].length > max || /[\u0000-\u001f\u007f]/u.test(value))
    throw new Error(`${field} must be text from 1 to ${max} characters.`);
  return value.trim();
}

function palette(value: unknown, field: string): Palette {
  const input = record(value, field);
  knownKeys(input, colors, `${field}.`);
  const result: Palette = {};
  for (const key of colors) {
    if (!(key in input)) continue;
    const color = input[key];
    if (typeof color !== "string" || !/^#[0-9a-f]{6}$/i.test(color))
      throw new Error(`${field}.${key} must be a six-digit hex color.`);
    result[key] = color;
  }
  return result;
}

export function readChatStyle(source: unknown): ChatStyle {
  if (typeof source !== "string" || !source.trim() || source.length > 16_384)
    throw new Error("Choose a Chat style JSON file.");
  let parsed: unknown;
  try {
    parsed = JSON.parse(source);
  } catch {
    throw new Error("The style file must contain valid JSON.");
  }
  const input = record(parsed, "Style");
  knownKeys(input, [
    "version",
    "name",
    "layout",
    "font",
    "density",
    "prompt",
    "tools",
    "outputPreview",
    "turnDivider",
    "footer",
    "light",
    "dark",
  ]);
  if (input.version !== 1) throw new Error("Style version must be 1.");
  const style: ChatStyle = {
    version: 1,
    name: shortText(input.name, 60, "name"),
    layout: choice(input.layout, layouts, "layout"),
  };
  if ("font" in input) style.font = choice(input.font, fonts, "font");
  if ("density" in input) style.density = choice(input.density, densities, "density");
  if ("prompt" in input) style.prompt = shortText(input.prompt, 8, "prompt");
  if ("tools" in input) style.tools = choice(input.tools, tools, "tools");
  if ("outputPreview" in input) {
    const count = input.outputPreview;
    if (typeof count !== "number" || !Number.isInteger(count) || count < 0 || count > 10)
      throw new Error("outputPreview must be a whole number from 0 to 10.");
    style.outputPreview = count;
  }
  if ("turnDivider" in input) {
    if (typeof input.turnDivider !== "boolean") throw new Error("turnDivider must be true or false.");
    style.turnDivider = input.turnDivider;
  }
  if ("footer" in input) {
    if (!Array.isArray(input.footer)) throw new Error("footer must be a list.");
    style.footer = [...new Set(input.footer.map((key: unknown) => choice(key, fields, "footer entry")))];
  }
  for (const mode of ["light", "dark"] as const) if (mode in input) style[mode] = palette(input[mode], mode);
  return style;
}

/** Show a small preview of stored output without changing what can be read when expanded. */
export function previewRows(output: string | undefined, count = 0): string {
  return count > 0 && output ? output.trimEnd().split("\n", count).join("\n").slice(0, 600) : "";
}
