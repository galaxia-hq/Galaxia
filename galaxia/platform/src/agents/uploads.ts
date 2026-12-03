// A file pasted or dropped into a message, kept in the home for its agent to read (the Python server's
// galaxia_home.py's `save_upload`; its media type guessed from its name as Python's mimetypes.guess_type guesses a
// picture's): agents.upload's -- what agents/ keeps, `<home>/uploads`.
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";

/** What a picture's media type is kept as. */
export const IMAGE_TYPES: Readonly<Record<string, string>> = {
  "image/png": ".png",
  "image/jpeg": ".jpg",
  "image/gif": ".gif",
  "image/webp": ".webp",
};

/** Python's mimetypes' types of a picture's names (what a message box is given), lower case or not. */
const GUESSED: Readonly<Record<string, string>> = {
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".jpe": "image/jpeg",
  ".gif": "image/gif",
  ".webp": "image/webp",
  ".svg": "image/svg+xml",
  ".bmp": "image/bmp",
  ".ico": "image/vnd.microsoft.icon",
  ".tif": "image/tiff",
  ".tiff": "image/tiff",
  ".heic": "image/heic",
  ".heif": "image/heif",
  ".avif": "image/avif",
  ".pdf": "application/pdf",
  ".txt": "text/plain",
};

/** A name's media type, as mimetypes.guess_type guesses it ("": none). */
export function guessType(name: string): string {
  const ext = path.extname(name);
  return GUESSED[ext] ?? GUESSED[ext.toLowerCase()] ?? "";
}

/** A picture's bytes (`data`) kept where the agent can read it -> {path}. ValueError (a caller's mistake): not a
 * picture of a type kept. */
export function saveUpload(folder: string, mime: string, data: Uint8Array): { path: string } {
  const ext = IMAGE_TYPES[mime];
  if (ext === undefined) {
    const err = new Error(`unsupported image type: ${mime || "unknown"}`);
    err.name = "ValueError";
    throw err;
  }
  fs.mkdirSync(folder, { recursive: true });
  const file = path.join(folder, crypto.randomUUID().replace(/-/g, "") + ext);
  fs.writeFileSync(file, data);
  return { path: file };
}
