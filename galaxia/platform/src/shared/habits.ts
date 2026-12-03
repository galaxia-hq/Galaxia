// Python's habits, where the platform's answers and its database must come out as the Python server's did (DESIGN.md,
// step 15, section 5: "the same" -- text by code points, Python's whitespace, its repr in a refusal's words, its
// datetime's isoformat in galaxia.db): small functions every part may use.

/** Python's str.split()'s whitespace (str.isspace): JavaScript's \s but U+FEFF, and with U+001C-U+001F and U+0085. */
const SPACE = "\\t\\n\\v\\f\\r\\x1c-\\x1f \\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000";
const SPACES = new RegExp(`[${SPACE}]+`, "g");
const ENDS = new RegExp(`^[${SPACE}]+|[${SPACE}]+$`, "g");

/** `" ".join(text.split())`: its spaces made one, its ends trimmed. */
export function oneLine(text: string): string {
  return text.replace(SPACES, " ").replace(ENDS, "");
}

const LINE_ENDS = new Set([0x0a, 0x0b, 0x0c, 0x0d, 0x1c, 0x1d, 0x1e, 0x85, 0x2028, 0x2029]);

/** `text.splitlines()`: its lines, each without its end (\r\n one end). */
export function splitlines(text: string): string[] {
  const out: string[] = [];
  let line = "";
  for (let i = 0; i < text.length; i++) {
    const c = text.charCodeAt(i);
    if (!LINE_ENDS.has(c)) {
      line += text[i];
      continue;
    }
    if (c === 0x0d && text.charCodeAt(i + 1) === 0x0a) i += 1;
    out.push(line);
    line = "";
  }
  if (line) out.push(line);
  return out;
}

/** `text.strip()`. */
export function strip(text: string): string {
  return text.replace(ENDS, "");
}

/** `text[:n]`: its first `n` code points. */
export function cut(text: string, n: number): string {
  const points = Array.from(text);
  return points.length <= n ? text : points.slice(0, n).join("");
}

/** `str(value or "")` of a JSON value, as the Python server read a body's field: "" for none, false, 0 and "". */
export function str(value: unknown): string {
  if (value === null || value === undefined || value === false || value === 0 || value === "") return "";
  return pyStr(value);
}

/** Python's str() of a JSON value (True, None, 1.5, ['a'], {'a': 1}). */
export function pyStr(value: unknown): string {
  return typeof value === "string" ? value : repr(value);
}

/** Python's repr() of a JSON value: a string quoted as Python quotes it. */
export function repr(value: unknown): string {
  if (value === null || value === undefined) return "None";
  if (value === true) return "True";
  if (value === false) return "False";
  if (typeof value === "number") return Number.isInteger(value) ? String(value) : String(value);
  if (typeof value === "string") {
    const quote = value.includes("'") && !value.includes('"') ? '"' : "'";
    let out = "";
    for (const ch of value) {
      const c = ch.codePointAt(0) as number;
      if (ch === "\\") out += "\\\\";
      else if (ch === quote) out += `\\${quote}`;
      else if (ch === "\n") out += "\\n";
      else if (ch === "\r") out += "\\r";
      else if (ch === "\t") out += "\\t";
      else if (c < 0x20 || c === 0x7f) out += `\\x${c.toString(16).padStart(2, "0")}`;
      else out += ch;
    }
    return `${quote}${out}${quote}`;
  }
  if (Array.isArray(value)) return `[${value.map(repr).join(", ")}]`;
  if (typeof value === "object")
    return `{${Object.entries(value as Record<string, unknown>)
      .map(([k, v]) => `${repr(k)}: ${repr(v)}`)
      .join(", ")}}`;
  return String(value);
}

/** Python's TypeError: a route answers it 500 "TypeError: ...", as any error not a ValueError. */
export class PyTypeError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "TypeError";
  }
}

/** A ValueError of Python's own words (int("x")): a caller's mistake, as a part's refusal is. */
export class PyValueError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ValueError";
  }
}

const INT = /^[+-]?\d+(_\d+)*$/;

/** Python's int() of a JSON value: a number cut to its integer, a bool 1 or 0, a string of digits read -- else its
 * ValueError or TypeError, in Python's words. */
export function pyInt(value: unknown): number {
  if (typeof value === "boolean") return value ? 1 : 0;
  if (typeof value === "number") {
    if (!Number.isFinite(value))
      throw value !== value
        ? new PyValueError("cannot convert float NaN to integer")
        : new Error("cannot convert float infinity to integer");
    return Math.trunc(value);
  }
  if (typeof value === "string") {
    const s = strip(value);
    if (INT.test(s)) return Number(s.replace(/_/g, ""));
    throw new PyValueError(`invalid literal for int() with base 10: ${repr(value)}`);
  }
  const kind = value === null || value === undefined ? "NoneType" : Array.isArray(value) ? "list" : "dict";
  throw new PyTypeError(`int() argument must be a string, a bytes-like object or a real number, not '${kind}'`);
}

/** Whether Python's `int(value)` would read it (pyInt without its error). */
export function intOrNull(value: unknown): number | null {
  try {
    return pyInt(value);
  } catch {
    return null;
  }
}

/** Python's truth of a JSON value. */
export function truthy(value: unknown): boolean {
  if (value === null || value === undefined || value === false || value === 0 || value === "") return false;
  if (Array.isArray(value)) return value.length > 0;
  if (typeof value === "object") return Object.keys(value as object).length > 0;
  return true;
}

/** Strings compared as Python compares them: by code points (JavaScript's `<` compares UTF-16 units). */
export function cmp(a: string, b: string): number {
  if (a === b) return 0;
  const x = Array.from(a);
  const y = Array.from(b);
  for (let i = 0; i < Math.min(x.length, y.length); i++) {
    const d = (x[i].codePointAt(0) as number) - (y[i].codePointAt(0) as number);
    if (d) return d;
  }
  return x.length - y.length;
}

/** Tuples compared as Python compares them: item by item, strings by code points, numbers by value, None first (for
 * a sort's key: Python would raise where None meets a number; here it comes first). */
export function cmpKeys(a: readonly unknown[], b: readonly unknown[]): number {
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    const x = a[i];
    const y = b[i];
    if (x === y) continue;
    if (x === null || x === undefined) return -1;
    if (y === null || y === undefined) return 1;
    if (typeof x === "string" && typeof y === "string") {
      const d = cmp(x, y);
      if (d) return d;
      continue;
    }
    if (typeof x === "boolean" || typeof y === "boolean") {
      const d = Number(x) - Number(y);
      if (d) return d;
      continue;
    }
    const d = (x as number) - (y as number);
    if (d) return d;
  }
  return a.length - b.length;
}

/** `sorted(items, key=key)`: a stable sort by Python's order of each item's key. */
export function sortedBy<T>(items: Iterable<T>, key: (item: T) => unknown[] | string | number): T[] {
  const keyed = [...items].map((item) => {
    const k = key(item);
    return { item, k: Array.isArray(k) ? k : [k] };
  });
  keyed.sort((p, q) => cmpKeys(p.k, q.k));
  return keyed.map((p) => p.item);
}

/** `sorted(strings)`. */
export function sortedStrings(items: Iterable<string>): string[] {
  return [...items].sort(cmp);
}

/** `s.lower()` (JavaScript's toLowerCase: the same but for a few letters, as `ß` and the Turkish dotted I). */
export function lower(s: string): string {
  return s.toLowerCase();
}

/** Seconds since the epoch as Python's `datetime.fromtimestamp(seconds, timezone.utc).isoformat()` writes them:
 * `2026-12-03T10:00:00.123456+00:00` (no fraction when it is whole). */
export function isoUtc(seconds: number): string {
  const micros = Math.round(seconds * 1e6);
  return isoMicros(micros);
}

/** Microseconds since the epoch, as isoUtc writes them. */
export function isoMicros(micros: number): string {
  const ms = Math.floor(micros / 1000);
  const extra = micros - ms * 1000;
  const d = new Date(ms);
  const pad = (n: number, w = 2) => String(n).padStart(w, "0");
  const frac = d.getUTCMilliseconds() * 1000 + extra;
  return (
    `${pad(d.getUTCFullYear(), 4)}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}` +
    `T${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}:${pad(d.getUTCSeconds())}` +
    (frac ? `.${pad(frac, 6)}` : "") +
    "+00:00"
  );
}

let lastMicros = 0;

/** Now, by the computer's clock, as Python's `datetime.now(timezone.utc).isoformat()` writes it (not the held clock,
 * which patched time.time alone): microseconds, each later than the one before. */
export function isoNow(): string {
  return isoMicros(nowMicros());
}

/** The computer's clock in microseconds, each read later than the one before. */
export function nowMicros(): number {
  const now = Math.round(performance.timeOrigin * 1000 + performance.now() * 1000);
  lastMicros = now > lastMicros ? now : lastMicros + 1;
  return lastMicros;
}
