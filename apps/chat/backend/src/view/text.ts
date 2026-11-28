// Python's ways with text, as chat_view.py and files.py use them -- so that what the view says is what they said: a
// string's length and its first n characters counted in code points (Python's), its whitespace Python's
// (str.split, strip), a number with its thousands marked ({:,}), and data.py's `_said` and `_clip`.

/** Python's whitespace (str.isspace): what str.split() and str.strip() take as it. */
const WS = "\\t\\n\\x0b\\x0c\\r\\x1c-\\x1f \\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000";
const RUNS = new RegExp(`[${WS}]+`, "g");
const LEFT = new RegExp(`^[${WS}]+`);
const RIGHT = new RegExp(`[${WS}]+$`);

export const strip = (s: string): string => s.replace(LEFT, "").replace(RIGHT, "");
export const rstrip = (s: string): string => s.replace(RIGHT, "");
/** str.split(): its words, no empty ones. */
export const words = (s: string): string[] =>
  strip(s)
    .split(RUNS)
    .filter((w) => w !== "");

/** len(s): code points, not UTF-16 units. */
export function pyLen(s: string): number {
  let n = s.length;
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i);
    if (c >= 0xd800 && c <= 0xdbff && i + 1 < s.length) {
      const d = s.charCodeAt(i + 1);
      if (d >= 0xdc00 && d <= 0xdfff) {
        n--;
        i++;
      }
    }
  }
  return n;
}

/** s[:n], in code points. */
export function pySlice(s: string, n: number): string {
  if (s.length <= n) return s;
  let points = 0,
    i = 0;
  while (i < s.length && points < n) {
    const c = s.charCodeAt(i);
    i += c >= 0xd800 && c <= 0xdbff && i + 1 < s.length && (s.charCodeAt(i + 1) & 0xfc00) === 0xdc00 ? 2 : 1;
    points++;
  }
  return s.slice(0, i);
}

/** f"{n:,}". */
export const thousands = (n: number): string => Math.trunc(n).toLocaleString("en-US");

const SAID = new Map<string, string>();

/** data.py's `_said`: a message's words as they are matched -- its spaces as one, a command run with `!` as the
 * harness gives it. Worked out once each (chat_view's `_said`'s cache). */
export function said(text: string | null | undefined): string {
  const t = text || "";
  let got = SAID.get(t);
  if (got === undefined) {
    got = words(strip(t).replace(/^!\s*/, "! ")).join(" ");
    if (SAID.size > 8192) SAID.clear();
    SAID.set(t, got);
  }
  return got;
}

/** data.py's `_clip`: every string in `value` at most `chars` long, the rest counted. A string the events' preview
 * cut (its `cuts`, by their paths under `path`) is counted at its whole size. */
export function clip(value: unknown, chars: number, cuts?: Map<string, number>, path: string = ""): unknown {
  if (typeof value === "string") {
    const size = cuts?.get(path) ?? pyLen(value);
    return size <= chars ? value : pySlice(value, chars) + `\n… (${thousands(size - chars)} more characters)`;
  }
  if (Array.isArray(value)) return value.map((v, i) => clip(v, chars, cuts, `${path}/${i}`));
  if (value && typeof value === "object") {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value)) out[k] = clip(v, chars, cuts, `${path}/${k}`);
    return out;
  }
  return value;
}
