// Text as Python makes it, for what the History view gives the model and the reader (DESIGN.md "Step 19b", phase 3b:
// the transcript and the search's snippets moved here from the agent layer, which wrote them in Python): a string's
// length and its slices by its code points, not UTF-16's units; its whitespace as str.split() and str.strip() know it;
// a number with its thousands marked ("{:,}"); a value as an f-string writes it; a value as json.dumps(ensure_ascii=False,
// indent=1) writes it -- so that each is what it was, character for character.
//
//   length(s), slice(s, a, b)   by code points (a lone surrogate one, as Python counts it)
//   strip(s), words(s)          s without whitespace at either end; " ".join(s.split()): its runs of spaces one
//   thousands(n)                f"{n:,}" of an integer
//   str(v), truthy(v)           f"{v}" of a JSON value; whether Python takes it as true
//   dumps(v)                    json.dumps(v, ensure_ascii=False, indent=1)

/** The characters Python's str.isspace() is true of (those str.split() and str.strip() take as whitespace). */
const SPACE = "\\t\\n\\x0b\\x0c\\r\\x1c-\\x1f \\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000";
const SPACES = new RegExp(`[${SPACE}]+`, "g");
const ENDS = new RegExp(`^[${SPACE}]+|[${SPACE}]+$`, "g");
const SURROGATE = /[\uD800-\uDFFF]/;

/** `s`'s length in code points. */
export function length(s: string): number {
  if (!SURROGATE.test(s)) return s.length;
  let n = 0;
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i);
    if (c >= 0xd800 && c <= 0xdbff && i + 1 < s.length) {
      const d = s.charCodeAt(i + 1);
      if (d >= 0xdc00 && d <= 0xdfff) i++;
    }
    n++;
  }
  return n;
}

/** s[a:b] as Python slices it, by code points (a, b at least 0; b none: to the end). */
export function slice(s: string, a: number, b?: number): string {
  if (!SURROGATE.test(s)) return s.slice(a, b);
  return Array.from(s).slice(a, b).join("");
}

export const strip = (s: string): string => s.replace(ENDS, "");

/** " ".join(s.split()). */
export const words = (s: string): string => strip(s).split(SPACES).filter(Boolean).join(" ");

/** f"{n:,}" of an integer. */
export function thousands(n: number): string {
  const digits = String(Math.abs(Math.trunc(n)));
  return (n < 0 ? "-" : "") + digits.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

/** Whether Python takes the value as true: not None, False, 0, "", [] or {}. */
export function truthy(v: unknown): boolean {
  if (v === null || v === undefined || v === false || v === 0 || v === "") return false;
  if (Array.isArray(v)) return v.length > 0;
  if (typeof v === "object") return Object.keys(v as object).length > 0;
  return true;
}

/** A float as Python's repr writes it: its shortest digits, in an exponent's form below 1e-4 and from 1e16. */
function float(x: number): string {
  if (Number.isNaN(x)) return "NaN";
  if (!Number.isFinite(x)) return x > 0 ? "Infinity" : "-Infinity";
  if (Number.isInteger(x)) return BigInt(x).toString(); // (an integer: a float's .0 lost on the way, JSON's numbers)
  const [mantissa, exp] = x.toExponential().split("e");
  const e = Number(exp);
  if (e < -4 || e >= 16) return `${mantissa}e${e < 0 ? "-" : "+"}${String(Math.abs(e)).padStart(2, "0")}`;
  return String(x);
}

/** f"{v}" of a JSON value: None, True, False, a number as Python writes it, a string as it is. */
export function str(v: unknown): string {
  if (v === null || v === undefined) return "None";
  if (v === true) return "True";
  if (v === false) return "False";
  if (typeof v === "number") return float(v);
  if (typeof v === "string") return v;
  return dumps(v); // (a list or a dict: not what Python's repr writes, nor met here)
}

const ESCAPES: Record<string, string> = {
  '"': '\\"',
  "\\": "\\\\",
  "\n": "\\n",
  "\r": "\\r",
  "\t": "\\t",
  "\b": "\\b",
  "\f": "\\f",
};

/** A string as json.dumps(ensure_ascii=False) writes it: only quotes, backslashes and control characters escaped. */
function quoted(s: string): string {
  // eslint-disable-next-line no-control-regex
  return `"${s.replace(/[\x00-\x1f"\\]/g, (c) => ESCAPES[c] ?? `\\u${c.charCodeAt(0).toString(16).padStart(4, "0")}`)}"`;
}

/** json.dumps(v, ensure_ascii=False, indent=1). */
export function dumps(v: unknown, depth = 0): string {
  if (v === null || v === undefined) return "null";
  if (v === true) return "true";
  if (v === false) return "false";
  if (typeof v === "number") return float(v);
  if (typeof v === "string") return quoted(v);
  const pad = "\n" + " ".repeat(depth + 1),
    end = "\n" + " ".repeat(depth);
  if (Array.isArray(v)) {
    if (!v.length) return "[]";
    return `[${v.map((x) => pad + dumps(x, depth + 1)).join(",")}${end}]`;
  }
  const entries = Object.entries(v as Record<string, unknown>);
  if (!entries.length) return "{}";
  return `{${entries.map(([k, x]) => `${pad}${quoted(k)}: ${dumps(x, depth + 1)}`).join(",")}${end}}`;
}
