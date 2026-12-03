// The pages of a file open for editing, as the docs/ tests make them (test/docs*.test.ts): a temporary folder with a
// file in it (`setUp`: notes.py), the rooms (LiveDocs, looked at by hand), a page's copy of the document from its
// stream's init, its typing and edits as Yjs updates, what it was sent, a conflict's lines as the page finds them.
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import * as Y from "yjs";
import { DocError, type Conn, type Room } from "@galaxia/livedocs/room";
import { LiveDocs } from "../src/docs/docs.ts";

export const TMP = fs.realpathSync(process.env.TMPDIR || os.tmpdir());

export type Event = [string, Record<string, unknown>];

export function drain(conn: Conn): Event[] {
  const out: Event[] = [];
  for (;;) {
    const item = conn.queue.takeNow();
    if (item === undefined) return out;
    out.push(item as Event);
  }
}

/** A page's copy of the document, from its stream's `init`. */
export function pageOf(init: Record<string, unknown>): { doc: Y.Doc; text: Y.Text } {
  const doc = new Y.Doc();
  Y.applyUpdate(doc, init.update as Uint8Array);
  return { doc, text: doc.getText("text") };
}

/** `f()`'s DocError, its words matching `said`. */
export function refuses(f: () => unknown, said: RegExp | string): void {
  assert.throws(f, (err: Error) => refused(err, said));
}

/** The DocError `f()`'s promise is refused with, its words matching `said`. */
export async function refusesLater(f: () => Promise<unknown>, said: RegExp | string): Promise<void> {
  await assert.rejects(f, (err: Error) => refused(err, said));
}

function refused(err: Error, said: RegExp | string): true {
  assert.ok(err instanceof DocError, `${err.name}: ${err.message}`);
  assert.match(err.message, typeof said === "string" ? new RegExp(said) : said);
  return true;
}

export let tmp = "";
export let root = "";
export let file = "";
export let editors: LiveDocs;

export function write(text: string, at = file): void {
  fs.writeFileSync(at, text);
  const st = fs.statSync(at);
  fs.utimesSync(at, st.atime, new Date(st.mtimeMs + 1 + Math.floor(Math.random() * 1000))); // a later mtime
}
export const disk = (at = file) => fs.readFileSync(at, "utf8");

export async function open(cid: string, client = 1) {
  const { room, conn } = await editors.join(file, root, cid, client);
  const events = drain(conn);
  assert.equal(events[0][0], "init");
  const { doc, text } = pageOf(events[0][1]);
  return { room, conn, doc, text };
}

/** A page's typing at `at`. */
export function type(room: Room, cid: string, doc: Y.Doc, at: number, what: string): void {
  const before = Y.encodeStateVector(doc);
  doc.getText("text").insert(at, what);
  room.edit(cid, Y.encodeStateAsUpdate(doc, before));
}

/** A page's edit: `old`'s first appearance made `now`. */
export function edit(room: Room, cid: string, doc: Y.Doc, old: string, now: string): void {
  const text = doc.getText("text");
  const before = Y.encodeStateVector(doc);
  const at = text.toString().indexOf(old);
  text.delete(at, old.length);
  text.insert(at, now);
  room.edit(cid, Y.encodeStateAsUpdate(doc, before));
}

/** The page's copy, with what it was sent since. */
export function sync(conn: Conn, doc: Y.Doc): void {
  for (const [name, v] of drain(conn)) if (name === "update") Y.applyUpdate(doc, v.update as Uint8Array);
}

/** A conflict's lines, as the page finds them: its UTF-16 positions in the document. */
export const region = (room: Room, c: Record<string, unknown>) =>
  room.text.toString().slice(c.from as number, c.to as number);
export const conflicts = (room: Room) => room.state().conflicts as Record<string, unknown>[];
export const zone = (room: Room) => (room.state().zone as number[][]).map(([a, b]) => region(room, { from: a, to: b }));
export const updates = (conn: Conn) => drain(conn).filter(([n]) => n === "update");

export function setUp(): void {
  tmp = fs.mkdtempSync(path.join(TMP, "gx-docs-"));
  root = tmp;
  file = path.join(root, "notes.py");
  write("def f():\n    return 1\n\nx = f()\n");
  editors = new LiveDocs({ watch: false }); // looked at by hand here (`check`)
}

export function tearDown(): void {
  editors.close();
  fs.rmSync(tmp, { recursive: true, force: true });
}
