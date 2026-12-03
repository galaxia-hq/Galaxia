// live_docs/: Go to file's list and what a file is shown as (tests/test_platform_editor_open.py's FileListTest and
// test_platform_editor_view.py's AboutTest, ported), and the shared files' calls as the gate hands them (calls.ts):
// each seat a stream of its own, a refusal in its words, what an actor changed asked of Chat's backend.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { afterEach, beforeEach, describe, it } from "node:test";
import { execFileSync } from "node:child_process";
import * as Y from "yjs";
import { answers } from "../src/live_docs/calls.ts";
import { Rooms } from "../src/live_docs/rooms.ts";
import { about, fileList, TEMP } from "../src/live_docs/files.ts";
import { AppError, Streamed, type CallContext } from "../src/protocols/dispatch.ts";
import { pageOf, refuses, TMP } from "./live_docs_pages.ts";

let tmp = "";
let root = "";

describe("Go to file's list", () => {
  let proj = "";
  beforeEach(() => {
    tmp = fs.mkdtempSync(path.join(TMP, "gx-files-"));
    proj = path.join(tmp, "proj");
    for (const p of [
      "a.py",
      "src/b.py",
      "src/deep/c.py",
      "node_modules/pkg/index.js",
      ".git_not/x.txt",
      "build/out.txt",
      "src/d.py.9" + TEMP,
    ]) {
      fs.mkdirSync(path.dirname(path.join(proj, p)), { recursive: true });
      fs.writeFileSync(path.join(proj, p), "x");
    }
  });
  afterEach(() => fs.rmSync(tmp, { recursive: true, force: true }));

  it("walks the nearest first", async () => {
    const got = await fileList(proj, proj);
    assert.ok(!got.git && !got.more);
    assert.deepEqual(got.files, ["a.py", ".git_not/x.txt", "build/out.txt", "src/b.py", "src/deep/c.py"]);
    assert.deepEqual((await fileList(path.join(proj, "src"), proj)).files, ["b.py", "deep/c.py"]);
  });

  it("stops a walk at its most", async () => {
    const got = await fileList(proj, proj, 2);
    assert.equal((got.files as string[]).length, 2);
    assert.equal(got.more, true);
  });

  it("does not follow a link to a folder", async () => {
    fs.symlinkSync(proj, path.join(proj, "src", "loop"));
    assert.ok(!((await fileList(proj, proj)).files as string[]).includes("src/loop/a.py"));
  });

  it("is git's in a git project", async () => {
    const git = (...a: string[]) => execFileSync("git", ["-C", proj, ...a], { stdio: "ignore" });
    git("init", "-q");
    fs.writeFileSync(path.join(proj, ".gitignore"), "build/\n");
    git("add", "a.py", "src/b.py");
    fs.rmSync(path.join(proj, "src", "b.py")); // deleted since it was added: not listed
    const got = await fileList(proj, proj);
    assert.equal(got.git, true);
    // tracked, and new ones git does not ignore; not build/ (ignored) nor node_modules (left out of listings)
    assert.deepEqual(got.files, [".gitignore", "a.py", ".git_not/x.txt", "src/deep/c.py"]);
    assert.deepEqual((await fileList(path.join(proj, "src"), proj)).files, ["deep/c.py"]);
  });

  it("refuses what is not a folder under its root", async () => {
    await assert.rejects(fileList(path.join(proj, "a.py"), proj), /not a directory/);
    await assert.rejects(fileList("/etc", proj), /not under/);
  });
});

describe("what a file is shown as", () => {
  const PNG = Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 0x0d]),
    Buffer.from("IHDR"),
    Buffer.from([...Array(200).keys()]),
  ]);
  beforeEach(() => {
    tmp = fs.mkdtempSync(path.join(TMP, "gx-about-"));
    root = tmp;
  });
  afterEach(() => fs.rmSync(tmp, { recursive: true, force: true }));
  const put = (name: string, body: Buffer | string) => {
    const p = path.join(root, name);
    fs.mkdirSync(path.dirname(p), { recursive: true });
    fs.writeFileSync(p, body);
    return p;
  };
  const of = (name: string, body: Buffer | string, max?: number) => about(put(name, body), root, max);

  it("is by its name", () => {
    for (const [name, kind, kindType] of [
      ["a.png", "image", "image/png"],
      ["a.JPG", "image", "image/jpeg"],
      ["a.pdf", "pdf", "application/pdf"],
      ["a.wav", "audio", "audio/wav"],
      ["a.mov", "video", "video/quicktime"],
      ["a.webm", "video", "video/webm"],
    ]) {
      const got = of(name, Buffer.from("\0\x01\x02\x03binary", "latin1"));
      assert.deepEqual([got.kind, got.type, got.text], [kind, kindType, false], name);
    }
  });

  it("is by its first bytes, with no name that says", () => {
    assert.equal(of("figure", PNG).kind, "image");
    const got = of("build/out", Buffer.from("%PDF-1.7\n%\xe2\xe3\xcf\xd3\n", "latin1"));
    assert.deepEqual([got.kind, got.type], ["pdf", "application/pdf"]);
    assert.equal(of("pic.dat", Buffer.from("RIFF\0\0\0\0WEBPVP8 ", "latin1")).type, "image/webp");
  });

  it("is text, served as plain text", () => {
    for (const name of ["a.html", "a.py", "a.ts", "README", "empty.txt"]) {
      // .ts: TypeScript, not a video
      const got = of(name, name === "empty.txt" ? "" : "<script>alert(1)</script>\n");
      assert.deepEqual([got.kind, got.type, got.text], ["text", "text/plain; charset=utf-8", true], name);
    }
  });

  it("is an image for an SVG, its text editable", () => {
    const got = of("d.svg", '<svg xmlns="http://www.w3.org/2000/svg"/>');
    assert.deepEqual([got.kind, got.type, got.text], ["image", "image/svg+xml", true]);
  });

  it("is text named as an image but text", () => {
    const got = of("plot.png", "version https://git-lfs.github.com/spec/v1\noid sha256:4d7a\nsize 12345\n");
    assert.deepEqual([got.kind, got.text], ["text", true]); // a Git LFS pointer
  });

  it("is a file, anything else", () => {
    assert.equal(of("a.zip", Buffer.from("PK\x03\x04\0\0rest", "latin1")).kind, "file");
    assert.equal(of("latin.txt", Buffer.from("café\n", "latin1")).kind, "file");
    const got = of("bytes.bin", Buffer.from([...Array(256).keys()]));
    assert.deepEqual([got.kind, got.type, got.text], ["file", "application/octet-stream", false]);
  });

  it("says text too large to edit", () => {
    const got = of("big.log", "a line\n".repeat(50), 100);
    assert.deepEqual([got.kind, got.text, got.max, got.size], ["text", false, 100, 350]);
  });

  it("is still text with a character cut at the end of what is looked at", () => {
    const body = Buffer.concat([Buffer.from("a".repeat(8192 - 1)), Buffer.from("é"), Buffer.from("more\n")]);
    assert.equal(of("cut.txt", body).kind, "text");
  });

  it("has its size, time and real path", () => {
    const p = put("real.png", PNG);
    const link = path.join(root, "link.png");
    fs.symlinkSync(p, link);
    const got = about(link, root);
    assert.deepEqual([got.path, got.real, got.name, got.size], [link, p, "link.png", PNG.length]);
    assert.ok(Math.abs((got.mtime as number) - fs.statSync(p).mtimeMs / 1000) < 0.001);
  });

  it("refuses what is not there, not a file, or not under its root", () => {
    refuses(() => about(path.join(root, "none.png"), root), "does not exist");
    refuses(() => about(root, root), "is not a file");
    refuses(() => about("/etc/hosts", root), "is not under");
  });
});

describe("the calls, as the gate hands them", () => {
  let file = "";
  let editors: Rooms;
  beforeEach(() => {
    tmp = fs.mkdtempSync(path.join(TMP, "gx-calls-"));
    root = tmp;
    file = path.join(root, "notes.py");
    fs.writeFileSync(file, "def f():\n    return 1\n\nx = f()\n");
    editors = new Rooms({ watch: false });
  });
  afterEach(() => {
    editors.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  });
  const ctx = (docs: boolean, seat = "panel:shelf:1"): CallContext => ({
    who: {
      name: "shelf",
      manifest: { name: "shelf", label: "Shelf", capabilities: { docs } } as never,
      firstParty: false,
      instanced: true,
      serves: null,
    },
    instance: { id: "0123456789abcdef", app: "shelf", gatherer: "g", folder: root },
    seat,
    panel: null,
    signal: new AbortController().signal,
  });
  const needs = {
    guard: async () => null,
    request: async () => ({ status: 200, body: Buffer.from('{"path": "p", "changes": [], "home": "/h"}') }),
  };

  it("streams a file's events to each seat, and an edit from one reaches the other", async () => {
    const calls = answers(editors, needs, null);
    const one = (await calls["docs.open"](ctx(true, "s1"), { path: file, root, client: 1 })) as Streamed;
    const it1 = one.items[Symbol.asyncIterator]();
    const init = (await it1.next()).value as { name: string; value: Record<string, unknown> };
    assert.deepEqual(
      [init.name, Object.keys(init.value).sort()],
      ["init", ["aware", "epoch", "state", "sv", "update"]],
    );
    assert.ok(init.value.update instanceof Uint8Array);
    assert.equal(((await it1.next()).value as { name: string }).name, "state");
    const two = (await calls["docs.open"](ctx(true, "s2"), { path: file, root, client: 2 })) as Streamed;
    const it2 = two.items[Symbol.asyncIterator]();
    const { doc } = pageOf(((await it2.next()).value as { value: Record<string, unknown> }).value);
    await it2.next(); // its state
    const before = Y.encodeStateVector(doc);
    doc.getText("text").insert(0, "# typed\n");
    const state = (await calls["docs.edit"](ctx(true, "s2"), {
      path: file,
      root,
      update: Y.encodeStateAsUpdate(doc, before),
    })) as Record<string, unknown>;
    assert.equal(state.dirty, true);
    let got = (await it1.next()).value as { name: string; value: Record<string, unknown> };
    while (got.name !== "update") got = (await it1.next()).value as typeof got;
    assert.ok(got.value.update instanceof Uint8Array);
    one.cancel?.();
    let n = 0;
    while (!(await it1.next()).done) assert.ok(++n < 5); // cancelled: over, once what came before it is taken
    assert.equal((await editors.state(file, root)).pages, 1); // and gone from the file's pages
    await two.items[Symbol.asyncIterator]().return?.(undefined); // a stream let go of: its page gone too
    assert.equal((await editors.state(file, root)).pages, 0);
  });

  it("refuses an app that does not ask docs, and a file not open, in their words", async () => {
    const calls = answers(editors, needs, null);
    await assert.rejects(
      async () => calls["docs.state"](ctx(false), { path: file, root }),
      (err: AppError) => err.status === 403 && /does not ask for the host's shared files/.test(err.message),
    );
    await assert.rejects(
      async () => calls["docs.state"](ctx(true), { path: file, root }),
      (err: AppError) => err.status === 400 && err.message === `${file} is not open. Open it again.`,
    );
    await assert.rejects(
      async () => calls["docs.approve"](ctx(true), { session: "s", on: true }),
      (err: AppError) => err.status === 404 && /agent branches were removed/.test(err.message),
    );
    await assert.rejects(
      async () => calls["docs.writers"](ctx(true), { dirs: [root], since: 0 }),
      (err: AppError) => err.status === 404 && err.message === "this platform reaches no agents",
    );
  });

  it("asks Chat's backend what an actor changed of a file, its failure 502", async () => {
    const asked: unknown[] = [];
    const calls = answers(
      editors,
      {
        guard: async () => null,
        request: async (app, method, p, query) => {
          asked.push([app, method, p, query]);
          return { status: 200, body: Buffer.from('{"path": "x", "changes": [], "home": "/h"}') };
        },
      },
      null,
    );
    const got = await calls["docs.changes"](ctx(true), { channel: "c 1(x)", path: file, since: 12.5 });
    assert.deepEqual(got, { path: "x", changes: [], home: "/h" });
    assert.deepEqual(asked, [
      ["chat", "GET", "chat/c%201%28x%29/changes", { group: "g", path: file, since: "12.5", cwd: "" }],
    ]);
    const failing = answers(
      editors,
      {
        guard: async () => null,
        request: async () => {
          throw new AppError("chat: no such app", 404);
        },
      },
      null,
    );
    await assert.rejects(
      async () => failing["docs.changes"](ctx(true), { channel: "c1", path: file, since: 0 }),
      (err: AppError) => err.status === 502 && err.message === "chat: chat: no such app",
    );
  });
});
