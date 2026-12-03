// Python's habits with text, where the merge must cut lines and count characters as livedocs.py did (DESIGN.md, step
// 15, section 5: text compared by code points): str.splitlines's line ends, a string's length in code points, its
// repr in a refusal's words.

/** The characters str.splitlines() ends a line at (\r\n one end). */
const ENDS = new Set([0x0a, 0x0b, 0x0c, 0x0d, 0x1c, 0x1d, 0x1e, 0x85, 0x2028, 0x2029]);

/** `text.splitlines(True)`: its lines, each with its end; the last without one if the text ends without one. */
export function lines(text: string): string[] {
  const out: string[] = [];
  let start = 0;
  for (let i = 0; i < text.length; i++) {
    const c = text.charCodeAt(i);
    if (!ENDS.has(c)) continue;
    if (c === 0x0d && text.charCodeAt(i + 1) === 0x0a) i += 1;
    out.push(text.slice(start, i + 1));
    start = i + 1;
  }
  if (start < text.length) out.push(text.slice(start));
  return out;
}

/** `len(text)`: its code points (a surrogate pair one). */
export function points(text: string): number {
  let n = text.length;
  for (let i = 0; i < text.length - 1; i++) {
    const c = text.charCodeAt(i);
    if (c >= 0xd800 && c <= 0xdbff) {
      const d = text.charCodeAt(i + 1);
      if (d >= 0xdc00 && d <= 0xdfff) {
        n--;
        i++;
      }
    }
  }
  return n;
}

/** `repr(text)`: a string quoted as Python quotes it. */
export function repr(text: string): string {
  const quote = text.includes("'") && !text.includes('"') ? '"' : "'";
  let out = "";
  for (const ch of text) {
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

/** `sum(map(len, items))` of strings, in UTF-16 units (JavaScript's positions). */
export function size(items: readonly string[]): number {
  let n = 0;
  for (const s of items) n += s.length;
  return n;
}
