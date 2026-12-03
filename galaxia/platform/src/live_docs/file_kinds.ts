// What the Editor shows a file as, when not its text (livedocs.py's `about`, VIEWS, TYPES, MAGIC, `_texty`): an image, a
// PDF, a sound, a video -- by its name's ending, else by its first bytes -- text, or none of them; and the media type
// its bytes are served as.
import fs from "node:fs";
import { DocError } from "@galaxia/livedocs/room";
import { lower } from "../shared/habits.ts";
import { MAX_BYTES, resolve } from "./files.ts";
import { basename, code, mtimeOf, osError } from "./paths.ts";

const SNIFF = 8192; // the bytes of a file looked at to tell what it is

// What the Editor shows a file as, when not its text (`about`): by its name's ending -- else by its first bytes (MAGIC) --
// and the media type its bytes are served as.
const VIEWS: Record<string, string> = {
  ...Object.fromEntries("png jpg jpeg gif webp bmp ico avif svg".split(" ").map((x) => [x, "image"])),
  pdf: "pdf",
  ...Object.fromEntries("mp3 wav ogg oga opus flac m4a aac".split(" ").map((x) => [x, "audio"])),
  ...Object.fromEntries("mp4 m4v webm mov ogv".split(" ").map((x) => [x, "video"])),
};
const TYPES: Record<string, string> = {
  png: "image/png",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  gif: "image/gif",
  webp: "image/webp",
  bmp: "image/bmp",
  ico: "image/x-icon",
  avif: "image/avif",
  svg: "image/svg+xml",
  pdf: "application/pdf",
  mp3: "audio/mpeg",
  wav: "audio/wav",
  ogg: "audio/ogg",
  oga: "audio/ogg",
  opus: "audio/ogg",
  flac: "audio/flac",
  m4a: "audio/mp4",
  aac: "audio/aac",
  mp4: "video/mp4",
  m4v: "video/mp4",
  webm: "video/webm",
  mov: "video/quicktime",
  ogv: "video/ogg",
};
const MAGIC: [number[], string][] = [
  [[0x25, 0x50, 0x44, 0x46, 0x2d], "pdf"],
  [[0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a], "png"],
  [[0xff, 0xd8, 0xff], "jpg"],
  [[0x47, 0x49, 0x46, 0x38, 0x37, 0x61], "gif"],
  [[0x47, 0x49, 0x46, 0x38, 0x39, 0x61], "gif"],
];

/** Where UTF-8 `bytes` first fails to decode, as Python's decoder says it (the start of the bad sequence); -1 none. */
export function utf8Error(bytes: Uint8Array): number {
  let i = 0;
  while (i < bytes.length) {
    const b = bytes[i];
    if (b < 0x80) {
      i++;
      continue;
    }
    let need: number;
    let lo = 0x80;
    let hi = 0xbf;
    if (b >= 0xc2 && b <= 0xdf) need = 1;
    else if (b >= 0xe0 && b <= 0xef) {
      need = 2;
      if (b === 0xe0) lo = 0xa0;
      if (b === 0xed) hi = 0x9f;
    } else if (b >= 0xf0 && b <= 0xf4) {
      need = 3;
      if (b === 0xf0) lo = 0x90;
      if (b === 0xf4) hi = 0x8f;
    } else return i;
    for (let k = 1; k <= need; k++) {
      if (i + k >= bytes.length) return i;
      const c = bytes[i + k];
      if (k === 1 ? c < lo || c > hi : c < 0x80 || c > 0xbf) return i;
    }
    i += need + 1;
  }
  return -1;
}

/** Whether a file's first bytes are text: no NUL, UTF-8 -- but for a character cut at their end. */
function texty(head: Uint8Array): boolean {
  if (head.includes(0)) return false;
  const at = utf8Error(head);
  return at < 0 || (head.length === SNIFF && at > head.length - 4);
}

/** os.path.splitext(name)[1]. */
function extOf(name: string): string {
  const dot = name.lastIndexOf(".");
  const sep = name.lastIndexOf("/");
  if (dot > sep) {
    for (let i = sep + 1; i < dot; i++) if (name[i] !== ".") return name.slice(dot);
  }
  return "";
}

/** What the Editor opens the file P (under R) as: {path, real (links followed), name, kind, type, size, mtime, text,
 * max}. `kind`: "image", "pdf", "audio" or "video" -- by its name's ending, else by its first bytes; one named so whose
 * first bytes are text (a Git LFS pointer, a placeholder) is "text" -- or "text" (UTF-8, as far as its first SNIFF
 * bytes say), else "file". `type`: the media type its bytes are served as -- text as plain text, never as a page.
 * `text`: whether the editor opens it (text, at most MAX_BYTES): an SVG's is too. */
export function about(file: string, root: string, max = MAX_BYTES): Record<string, unknown> {
  const real = resolve(file, root);
  let st: fs.BigIntStats;
  try {
    st = fs.statSync(real, { bigint: true });
  } catch (err) {
    if (code(err) === "ENOENT") throw new DocError(`${file} does not exist`);
    throw osError(err, real);
  }
  if (!st.isFile()) throw new DocError(`${file} is not a file`);
  let head: Buffer;
  try {
    const fd = fs.openSync(real, "r");
    try {
      const buf = Buffer.alloc(SNIFF);
      let got = 0;
      for (;;) {
        const n = fs.readSync(fd, buf, got, SNIFF - got, null);
        if (!n) break;
        got += n;
        if (got >= SNIFF) break;
      }
      head = buf.subarray(0, got);
    } finally {
      fs.closeSync(fd);
    }
  } catch (err) {
    if (code(err) === "EACCES" || code(err) === "EPERM") throw new DocError(`no permission to read ${file}`);
    throw osError(err, real);
  }
  const name = basename(file.replace(/\/+$/, "")) || basename(real);
  const ext = lower(extOf(name).slice(1));
  const starts = (magic: number[]) => magic.every((b, i) => head[i] === b);
  let sniffed: string | null = MAGIC.find(([magic]) => starts(magic))?.[1] ?? null;
  if (
    !sniffed &&
    head.subarray(0, 4).toString("latin1") === "RIFF" &&
    head.subarray(8, 12).toString("latin1") === "WEBP"
  )
    sniffed = "webp";
  const isText = texty(head);
  let named: string | null = VIEWS[ext] ?? null;
  if (named && ext !== "svg" && isText && head.length && !sniffed) named = null; // named as one, but text
  const kind = named || (sniffed ? VIEWS[sniffed] : isText ? "text" : "file");
  const shown = named ? ext : sniffed;
  const kindType = kind !== "text" ? (TYPES[shown || ""] ?? null) : null;
  return {
    path: file,
    real,
    name,
    kind,
    type: kindType || (isText ? "text/plain; charset=utf-8" : "application/octet-stream"),
    size: Number(st.size),
    mtime: mtimeOf(st),
    text: isText && st.size <= BigInt(max),
    max,
  };
}
