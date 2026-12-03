// Objects keyed by names, their keys in the order they were put in, as a Python dict keeps them (DESIGN.md, step 15,
// section 5: "keys in the same order where order means something -- JavaScript puts integer-like keys first").
//
// A plain object lists a key that reads as an array's index ("0", "10", but not "01" or "-1") before every other, in
// numeric order, whatever order it was put in: a group named "10" beside "9" and "g" comes first, before "9", where the
// Python server -- rows read ORDER BY group_name into a dict -- answers "10", "9", "g". A `keyed` object is a plain
// object to everything that reads it (property access, `in`, Object.hasOwn, JSON.stringify, Object.keys and entries,
// for...in) but lists its keys in the order they were put in: one put in again keeps its place, one deleted and put in
// again goes last, as in a dict. A copy made with a spread or Object.fromEntries is a plain object again: `copied`
// copies a value keeping each object's order.
//
// Used where the platform answers with an object keyed by groups, actors or instances' names (the home's titles,
// saved, seen, hiding, folders, places, tasks; the folders' `filed`; the marks; the catalog's windows): the JSON
// writer (shared/http.ts's `dumps`), the sockets' (connections/http/sockets.ts) and the home's patches
// (overview/records.ts) list their keys with Object.entries, which follows this order.

const ORDER = Symbol("keys in the order put in");

type Row<T> = Record<string, T>;

/** A plain object, empty or of `entries`, that lists its keys in the order they were put in (module doc). */
export function keyed<T = unknown>(entries?: Iterable<readonly [string, T]>): Row<T> {
  const order: string[] = [];
  const target: Row<T> = {};
  Object.defineProperty(target, ORDER, { value: order, enumerable: false });
  const out = new Proxy(target, {
    defineProperty(t, k, d) {
      if (typeof k === "string" && !Object.hasOwn(t, k)) order.push(k);
      return Reflect.defineProperty(t, k, d);
    },
    deleteProperty(t, k) {
      if (typeof k === "string" && Object.hasOwn(t, k)) order.splice(order.indexOf(k), 1);
      return Reflect.deleteProperty(t, k);
    },
    ownKeys(t) {
      return [...order, ...Object.getOwnPropertySymbols(t)];
    },
  });
  if (entries) for (const [k, v] of entries) out[k] = v;
  return out;
}

/** Whether `v` is a `keyed` object. */
export function isKeyed(v: unknown): boolean {
  return !!v && typeof v === "object" && Object.getOwnPropertySymbols(v).includes(ORDER);
}

/** Whether JavaScript lists `key` before an object's other keys (an array index: "0" to "4294967294", no leading 0). */
export function isIndexName(key: string): boolean {
  return /^(?:0|[1-9][0-9]{0,9})$/.test(key) && Number(key) < 4294967295;
}

/** A deep copy of a JSON value (what JSON.parse(JSON.stringify(v)) makes) in which each object keeps its keys' order:
 * a `keyed` one, or one with a key named as an index, is copied `keyed`. */
export function copied<T>(v: T): T {
  return copy(v, null) as T;
}

/** @galaxia/protocol's `pack` -- a message's JSON value, each byte array in it {"$bytes": [offset, length]} into the
 * one blob sent after it: [value, blob], or [value, null] when it holds none -- its objects' keys kept in their order
 * (`copied`), where `pack` makes each a plain object again. The caller says the blob's size (`bytes`). */
export function packed(message: unknown): [Row<unknown>, Uint8Array | null] {
  const parts: Uint8Array[] = [];
  const at = { size: 0 };
  const value = copy(message, (b) => {
    parts.push(b);
    at.size += b.length;
    return { [BYTES]: [at.size - b.length, b.length] };
  }) as Row<unknown>;
  if (!at.size) return [value, null];
  const blob = new Uint8Array(at.size);
  let put = 0;
  for (const p of parts) {
    blob.set(p, put);
    put += p.length;
  }
  return [value, blob];
}

const BYTES = "$bytes"; // (@galaxia/protocol's)

function copy(v: unknown, bytes: ((b: Uint8Array) => unknown) | null): unknown {
  if (v === null || typeof v !== "object") return typeof v === "number" && !Number.isFinite(v) ? null : v;
  if (bytes && (v instanceof ArrayBuffer || ArrayBuffer.isView(v)))
    return bytes(v instanceof ArrayBuffer ? new Uint8Array(v) : new Uint8Array(v.buffer, v.byteOffset, v.byteLength));
  if (Array.isArray(v)) return v.map((x) => (x === undefined || typeof x === "function" ? null : copy(x, bytes)));
  const json = (v as { toJSON?: () => unknown }).toJSON;
  if (typeof json === "function" && !bytes) return copy(json.call(v), bytes); // (as JSON.stringify; `pack` reads none)
  const entries = Object.entries(v as Row<unknown>).filter(([, x]) => x !== undefined && typeof x !== "function");
  if (isKeyed(v) || entries.some(([k]) => isIndexName(k))) return keyed(entries.map(([k, x]) => [k, copy(x, bytes)]));
  const out: Row<unknown> = {};
  for (const [k, x] of entries) out[k] = copy(x, bytes);
  return out;
}
