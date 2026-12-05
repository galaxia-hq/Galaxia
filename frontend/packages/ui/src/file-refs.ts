// PICTURES AND PATHS a message names, as the agent's machine has them (a message drawn: md.ts's box). A picture an
// agent's markdown shows from a file (`![words](/path/shot.png)`; md.ts keeps its path in data-file, so the browser
// never asks the panel's own origin for it) drawn from the file's bytes, read where the agent's own tools read it (its
// executor's machine: the platform's agents.image_file), inside a link to the file; one that can't be read is that
// link alone, its words, and why on hover. A span of inline code that is only an absolute path (`/Users/me/app/x.py`,
// `~/notes.md`, a `:12` or `#L12` line after it) made a link to that file or folder where it is there on the agent's
// machine (agents.paths) -- one that isn't there, or that its executor may not reach, left as written. Each link a
// file's path as md.ts marks one (data-path): the page opens it in an app that shows files, on the agent's machine
// (the compositor's pane-links.ts, openFileLink).
//
// What reads them is the panel's own (setAgentFiles: Chat's, for the agent of the pane a box is in); none set (another
// panel), each picture the link to its file, and paths as written. What was read kept while the page is: a picture's
// URL (the oldest let go past KEPT_PICTURES), a path found; a path not found asked again after MISS_FOR.

/** An agent, as its files are read for it: its group and id. */
export interface AgentRef {
  group: string;
  channel: string;
}
/** What is at a path on the agent's machine (agents.paths' item): as written there, its kind (null: nothing). */
export interface PathSeen {
  path: string;
  type: string | null;
}
/** How a panel reads an agent's files (Chat's: the platform's agents.paths and agents.image_file). */
export interface AgentFiles {
  /** the agent whose message `node` is in; null: none */
  agentOf(node: Element): AgentRef | null;
  /** what is at each of `paths` (64 at most), in their order */
  paths(agent: AgentRef, paths: string[]): Promise<PathSeen[]>;
  /** a picture file's bytes, its media type, and its path as there (`~` and a relative one made whole) */
  image(agent: AgentRef, path: string): Promise<{ type: string; data: Uint8Array; path?: string }>;
}

/** How many pictures' URLs are kept. */
export const KEPT_PICTURES = 64;
/** How long a path found not to be there is taken as not there, before it is asked again (ms). */
export const MISS_FOR = 30_000;
/** The most paths one ask names (agents.paths'). */
const MOST_PATHS = 64;

let reader: AgentFiles | null = null;
const pictures = new Map<string, Promise<{ url: string; path: string }>>();
const seen = new Map<string, { at: number; got: Promise<PathSeen | null>; found?: boolean }>();

/** How the agents' files are read, from now (null: not here); what was read before let go. */
export function setAgentFiles(read: AgentFiles | null): void {
  reader = read;
  forget();
}
/** Everything read let go (a test's fresh start; setAgentFiles'). */
export function forget(): void {
  for (const got of pictures.values())
    void got.then(
      (p) => URL.revokeObjectURL(p.url),
      () => {},
    );
  pictures.clear();
  seen.clear();
}

const key = (a: AgentRef, path: string) => `${a.group}\u0000${a.channel}\u0000${path}`;

/** A path as an agent wrote it in a link or a picture's source: a file:// URL's path, %-escapes undone. */
export function pathOfSource(src: string): string {
  let s = src.trim().replace(/^file:\/\/(?:localhost)?(?=\/)/i, "");
  try {
    s = decodeURI(s);
  } catch {
    // (written with a lone %: as written)
  }
  return s;
}

// A span of inline code that is only a path: absolute (or from its user's home), not a URL's, no space or shell sign
// in it, perhaps a line after it (`:12`, `:12:3`, `#L12`).
const PATH_IN_CODE =
  /^((?:~\/|\/)(?!\/)[^\s*?$|;&<>'"`(){}\\]*?[^\s*?$|;&<>'"`(){}\\.,:])(?::(\d+)(?::\d+)?|#L(\d+))?$/;
// Where a path is left as written: in a link already, a block of code, math.
const NOT_IN = "a, pre, .katex";

/** A span of inline code's text, as a path and its line; null: not only a path. */
export function pathInCode(text: string): { path: string; line: number } | null {
  const m = PATH_IN_CODE.exec(text.trim());
  if (!m || m[1].includes("://") || m[1] === "~/") return null;
  return { path: m[1], line: Number(m[2] || m[3] || 0) };
}

/** The pictures and paths in `box` (a message drawn) drawn from the agent's machine (module doc). */
export function drawFiles(box: HTMLElement): void {
  if (!box.isConnected) {
    // (a box made before it is put in its pane, md.ts's markdown(): whose agent it is known once it is there)
    requestAnimationFrame(() => {
      if (box.isConnected) drawFiles(box);
    });
    return;
  }
  for (const img of box.querySelectorAll<HTMLImageElement>("img[data-file]")) drawPicture(img);
  linkPaths(box);
}

/** A link to a file's path, as md.ts marks one (data-path): what the page opens in an app that shows files. */
function fileLink(path: string, cls = ""): HTMLAnchorElement {
  const a = document.createElement("a");
  a.setAttribute("href", path);
  a.setAttribute("data-path", "");
  if (cls) a.className = cls;
  return a;
}

function drawPicture(img: HTMLImageElement): void {
  if (img.dataset.asked) return;
  img.dataset.asked = "1";
  const file = pathOfSource(img.dataset.file || "");
  // (a link to its file around it -- one from its user's home, `~/...`, a link once its machine has said whose: the page
  // can't say)
  let around: HTMLElement | null = img.closest("a");
  if (!around) {
    around = file.startsWith("~") ? document.createElement("span") : fileLink(file);
    around.classList.add("md-picture");
    img.replaceWith(around);
    around.append(img);
  }
  const agent = reader?.agentOf(img) ?? null;
  if (!reader || !agent || !file) return unread(img, around, file, "");
  const k = key(agent, file);
  let got = pictures.get(k);
  if (!got) {
    got = reader.image(agent, file).then(({ type, data, path }) => ({
      url: URL.createObjectURL(new Blob([data as BlobPart], { type })),
      path: path || file,
    }));
    got.catch(() => pictures.delete(k)); // (asked again when next drawn)
    pictures.set(k, got);
    for (const [old, p] of pictures) {
      if (pictures.size <= KEPT_PICTURES) break;
      pictures.delete(old);
      void p.then(
        (made) => URL.revokeObjectURL(made.url),
        () => {},
      );
    }
  }
  const at = around;
  got.then(
    ({ url, path }) => {
      if (!img.isConnected) return;
      img.src = url;
      if (at.tagName === "A") {
        if (at.classList.contains("md-picture")) at.setAttribute("href", path);
      } else {
        const link = fileLink(path);
        link.className = at.className;
        at.replaceWith(link);
        link.append(img);
      }
    },
    (err: Error) => {
      if (img.isConnected) unread(img, at, file, err?.message || String(err));
    },
  );
}

/** A picture not read: the link to its file, its words (its path, with none), why on hover. */
function unread(img: HTMLImageElement, around: HTMLElement, file: string, why: string): void {
  around.classList.add("md-picture-unread");
  around.title = why ? `${file}: ${why}` : file;
  around.replaceChildren(document.createTextNode(img.alt || file));
}

function linkPaths(box: HTMLElement): void {
  if (!reader) return;
  const asks = new Map<string, { agent: AgentRef; spans: [HTMLElement, { path: string; line: number }][] }>();
  for (const code of box.querySelectorAll<HTMLElement>("code")) {
    if (code.closest(NOT_IN) || code.childElementCount) continue;
    const p = pathInCode(code.textContent || "");
    const agent = p ? reader.agentOf(code) : null;
    if (!p || !agent) continue;
    const k = `${agent.group}\u0000${agent.channel}`;
    const ask = asks.get(k) || { agent, spans: [] };
    ask.spans.push([code, p]);
    asks.set(k, ask);
  }
  for (const { agent, spans } of asks.values()) {
    const found = lookUp(
      agent,
      spans.map(([, p]) => p.path),
    );
    for (const [code, p] of spans)
      void found.get(p.path)!.then((s) => {
        if (!s || !s.type || !code.isConnected || code.closest(NOT_IN)) return;
        const a = fileLink(s.path + (p.line ? `#L${p.line}` : ""), "md-path");
        a.title = s.type === "folder" ? `${s.path} (a folder)` : s.path;
        code.replaceWith(a);
        a.append(code);
      });
  }
}

/** What is at each of `paths` for `agent`: each kept answer, the rest asked at once (MOST_PATHS a time). */
function lookUp(agent: AgentRef, paths: string[]): Map<string, Promise<PathSeen | null>> {
  const out = new Map<string, Promise<PathSeen | null>>();
  const now = Date.now();
  const ask: string[] = [];
  for (const p of paths) {
    if (out.has(p)) continue;
    const had = seen.get(key(agent, p));
    if (had && !(had.at + MISS_FOR < now && !had.found)) {
      out.set(p, had.got);
      continue;
    }
    out.set(p, Promise.resolve(null)); // (replaced below)
    ask.push(p);
  }
  for (let i = 0; i < ask.length; i += MOST_PATHS) {
    const some = ask.slice(i, i + MOST_PATHS);
    const got = reader!.paths(agent, some).catch(() => [] as PathSeen[]);
    some.forEach((p, j) => {
      const entry: { at: number; got: Promise<PathSeen | null>; found?: boolean } = {
        at: now,
        got: got.then((list) => {
          const s = list[j] || null;
          entry.found = !!s?.type;
          return s;
        }),
      };
      seen.set(key(agent, p), entry);
      out.set(p, entry.got);
    });
  }
  return out;
}
