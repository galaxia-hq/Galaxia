// A call's arguments read as the Python server read them (its str(), int(), float(), bytes(), list()), so that a
// value given wrongly is refused in Python's words: what agents/' calls take of their arguments.
import { pyInt, PyTypeError, PyValueError, pyStr, strip, truthy } from "../shared/habits.ts";

export { pyInt, pyStr, truthy };

type Row = Record<string, unknown>;

/** `str(a[name])` where the argument is given, else null (`str(a[name]) if a.get(name) else None`). */
export function optional(a: Row, name: string): string | null {
  return truthy(a[name]) ? pyStr(a[name]) : null;
}

/** `default if a.get(name) is None else int(a[name])`. */
export function number(a: Row, name: string, dflt: number): number {
  return a[name] === null || a[name] === undefined ? dflt : pyInt(a[name]);
}

/** `int(a[name]) if a.get(name) is not None else None`. */
export function intOrNone(a: Row, name: string): number | null {
  return a[name] === null || a[name] === undefined ? null : pyInt(a[name]);
}

/** `int(a.get(name) or dflt)`. */
export function intOr(a: Row, name: string, dflt: number): number {
  return pyInt(truthy(a[name]) ? a[name] : dflt);
}

/** `str(a.get(name) or "") or None`. */
export function textOrNone(a: Row, name: string): string | null {
  const got = truthy(a[name]) ? pyStr(a[name]) : "";
  return got || null;
}

/** Python's float() of a JSON value. */
export function pyFloat(value: unknown): number {
  if (typeof value === "boolean") return value ? 1 : 0;
  if (typeof value === "number") return value;
  if (typeof value === "string") {
    const s = strip(value).replace(/_/g, "");
    if (/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test(s)) return Number(s);
    if (/^[+-]?(inf|infinity)$/i.test(s)) return s.startsWith("-") ? -Infinity : Infinity;
    if (/^[+-]?nan$/i.test(s)) return NaN;
    throw new PyValueError(`could not convert string to float: '${value}'`);
  }
  const kind = value === null || value === undefined ? "NoneType" : Array.isArray(value) ? "list" : "dict";
  throw new PyTypeError(`float() argument must be a string or a real number, not '${kind}'`);
}

/** Python's bytes() of a value: bytes as they are, a list of numbers each a byte, a number that many zeros. */
export function pyBytes(value: unknown): Buffer {
  if (value instanceof Uint8Array) return Buffer.from(value);
  if (Array.isArray(value)) {
    if (!value.every((x) => Number.isInteger(x)))
      throw new PyTypeError(
        `'${typeName(value.find((x) => !Number.isInteger(x)))}' object cannot be interpreted as an integer`,
      );
    if (!value.every((x) => (x as number) >= 0 && (x as number) < 256))
      throw new PyValueError("bytes must be in range(0, 256)");
    return Buffer.from(value as number[]);
  }
  if (typeof value === "number" && Number.isInteger(value)) {
    if (value < 0) throw new PyValueError("negative count");
    return Buffer.alloc(value);
  }
  if (typeof value === "string") throw new PyTypeError("string argument without an encoding");
  throw new PyTypeError(`cannot convert '${typeName(value)}' object to bytes`);
}

/** Python's list() of a JSON value: a list as it is, a string's characters, an object's keys. */
export function pyList(value: unknown): unknown[] {
  if (Array.isArray(value)) return [...value];
  if (typeof value === "string") return Array.from(value);
  if (value && typeof value === "object" && !(value instanceof Uint8Array)) return Object.keys(value);
  throw new PyTypeError(`'${typeName(value)}' object is not iterable`);
}

/** Python's dict() of a JSON value: an object's copy. */
export function pyDict(value: unknown): Row {
  if (value && typeof value === "object" && !Array.isArray(value) && !(value instanceof Uint8Array))
    return { ...(value as Row) };
  if (Array.isArray(value)) {
    const out: Row = {};
    for (const pair of value) {
      if (!Array.isArray(pair) || pair.length !== 2)
        throw new PyValueError("dictionary update sequence element #0 has length 1; 2 is required");
      out[pyStr(pair[0])] = pair[1];
    }
    return out;
  }
  throw new PyTypeError(`'${typeName(value)}' object is not iterable`);
}

function typeName(value: unknown): string {
  if (value === null || value === undefined) return "NoneType";
  if (typeof value === "boolean") return "bool";
  if (typeof value === "number") return Number.isInteger(value) ? "int" : "float";
  if (typeof value === "string") return "str";
  if (Array.isArray(value)) return "list";
  return "dict";
}
