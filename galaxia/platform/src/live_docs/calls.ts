// The shared files' calls (apps/calls.py's docs.*, app_docs.py's HostDocs): each connection an editor of a file of its
// own (its `seat`), as each page is -- a panel's socket one, an app's backend's connection one per instance -- so a
// panel and its backend, or two panels, edit a live file side by side. Only an app whose manifest asks `docs` is given
// them (the gate's check; here again, as Python's `_docs` did). Every refusal an AppError: the file's (a DocError), an
// OS error's and the agent service's 400 in their own words; an actor's changes, Chat's backend's (chat_turns.py:
// what makes an agent's turns), 502 where it could not be asked.
//
//   docs.listing {dir, root, since?}    the folder's entries (Rooms.listing)
//   docs.about {path, root}             what the file is (files.ts's `about`)
//   docs.create {path, root, folder?}   a new empty file, or folder
//   docs.files {dir, root}              Go to file's list
//   docs.open {path, root, client, hold?}   a stream of the file's events (Room.join's: init, update, aware, left,
//                                       state), each {name, value} -- a Yjs update, state vector or awareness update
//                                       as bytes -- until another stream of the same seat takes its place
//   docs.edit, docs.aware {path, root, update}, docs.hold {path, root, how}, docs.state, docs.save, docs.clear_zone
//   {path, root}, docs.settle {path, root, conflict, take, text?, theirs?, mine?}, docs.view {path, root, channel?},
//   docs.put {path, root, seen, wanted, by, how}
//   docs.changes {channel, path, since, cwd?}   what the actor changed of the file since then: Chat's backend's
//   docs.writers {dirs, since}          who changed each entry of the folders (AgentAPI's `writers`)
//   docs.branches, docs.approve, docs.decide   agent branches were removed (they stay in protocol 1.x): none, refused
//   edits.check {path, caller}          (1.6) whether `caller`, an agent of the instance's group, may change `path` now:
//                                       why not, or null -- the edit guard its own edit tools are held to
//                                       (/api/apps/guard's rule: an app it is attached to that asks `edit_guard`),
//                                       asked by an app before it writes for an agent (an executor: step 23)
import { DocError } from "@galaxia/livedocs/room";
import { AppError, Streamed, type Answer, type CallContext } from "../protocols/dispatch.ts";
import type { AgentCalls } from "../protocols/services.ts";
import type { DocsNeeds } from "../protocols/live_docs.ts";
import type { Rooms } from "./rooms.ts";
import { about, create, fileList, PyOSError } from "./files.ts";

type Row = Record<string, unknown>;

/** The app whose backend makes an agent's turns (chat_turns.py's CHAT). */
export const CHAT = "chat";

/** Python's `str(v)` of a query's value: a number as Python writes it, a whole one without ".0" as JSON had it. */
const str = (v: unknown): string => (typeof v === "string" ? v : JSON.stringify(v));

/** urllib.parse.quote(text, safe=""). */
function quote(text: string): string {
  return encodeURIComponent(text).replace(/[!'()*]/g, (c) => `%${c.charCodeAt(0).toString(16).toUpperCase()}`);
}

/** An answer's errors as HostDocs's `_call` says them: a DocError, an OS error, the agent service's -- 400 in their own
 * words. */
function refused(err: unknown): unknown {
  if (err instanceof AppError) return err;
  const e = err as Error & { kind?: unknown };
  if (err instanceof DocError || err instanceof PyOSError) return new AppError(e.message, 400);
  if (e && (e.name === "RpcError" || e.name === "Refused") && typeof e.kind === "string")
    return new AppError(e.message, 400);
  return err;
}

/** GET Chat's backend's `path` with `query` (null values left out): its JSON answer, or {error: why} (chat_turns.py's
 * `ask`). */
export async function askChat(needs: DocsNeeds, path: string, query: Record<string, unknown>): Promise<unknown> {
  let r;
  try {
    const q: Record<string, string> = {};
    for (const [k, v] of Object.entries(query)) if (v !== null && v !== undefined) q[k] = str(v);
    r = await needs.request(CHAT, "GET", path, q);
  } catch (err) {
    return { error: `${CHAT}: ${(err as Error)?.message ?? String(err)}` }; // an app's failure is said, not raised
  }
  let got: unknown;
  try {
    got = JSON.parse(r.body.toString("utf8") || "null");
  } catch {
    got = null;
  }
  if (r.status >= 400) {
    const why =
      got && typeof got === "object" && !Array.isArray(got)
        ? (got as Record<string, unknown>).message || (got as Record<string, unknown>).error
        : r.body.toString("utf8");
    return { error: `${CHAT}: ${why || r.status}` };
  }
  return got && typeof got === "object" && !Array.isArray(got) ? got : { error: `${CHAT}: not an answer` };
}

/** What the actor changed of the file since `since` (Chat's backend's chat/<C>/changes: chat_turns.py's `changes`). */
export function changesOf(
  needs: DocsNeeds,
  group: string,
  channel: string,
  file: string,
  since: unknown,
  cwd: unknown,
): Promise<unknown> {
  return askChat(needs, `chat/${quote(channel)}/changes`, { group, path: file, since, cwd: cwd || "" });
}

/** docs.approve, docs.decide: agent branches were removed, and stay in protocol 1.x (definition.py). */
const noBranch: Answer = () => {
  throw new AppError("no actor works on a branch of its own: agent branches were removed", 404);
};

const onlyError = (got: unknown): got is { error: unknown } =>
  !!got && typeof got === "object" && !Array.isArray(got) && Object.keys(got).length === 1 && "error" in got;

/** The gate's answers of docs.* (module doc). */
export function answers(docs: Rooms, needs: DocsNeeds, agents: AgentCalls | null): Record<string, Answer> {
  /** The app may use the shared files: its manifest asks them (checked already: a host's own check too). */
  const use = (c: CallContext): Rooms => {
    if (!c.who.manifest.capabilities?.docs)
      throw new AppError(`${c.who.name} does not ask for the host's shared files (capabilities.docs)`, 403);
    return docs;
  };
  const wrap =
    (f: (c: CallContext, a: Record<string, unknown>) => unknown): Answer =>
    async (c, a) => {
      try {
        return await f(c, a);
      } catch (err) {
        throw refused(err);
      }
    };
  const s = (v: unknown): string => v as string;
  const opt = (v: unknown): string | null => (v === undefined || v === null ? null : (v as string));
  return {
    "docs.listing": wrap((c, a) => use(c).listing(s(a.dir), s(a.root), (a.since as number | undefined) ?? null)),
    "docs.about": wrap((c, a) => (use(c), about(s(a.path), s(a.root), docs.maxBytes))),
    "docs.create": wrap((c, a) => (use(c), create(s(a.path), s(a.root), !!a.folder))),
    "docs.files": wrap((c, a) => (use(c), fileList(s(a.dir), s(a.root)))),
    "docs.open": wrap(async (c, a) => {
      const { room, conn } = await use(c).join(
        s(a.path),
        s(a.root),
        c.seat,
        Math.trunc(Number(a.client)),
        s(a.hold) || "zone",
      );
      const leave = () => {
        try {
          void docs.leave(room, conn).catch(() => undefined); // (in its turn: after a merge of its room's, say)
        } finally {
          conn.queue.put(null);
        }
      };
      return new Streamed(
        (async function* () {
          try {
            while (!c.signal.aborted) {
              const item = await conn.queue.take();
              if (item === null) return;
              yield { name: item[0], value: item[1] };
            }
          } finally {
            leave();
          }
        })(),
        () => conn.queue.put(null),
      );
    }),
    "docs.edit": wrap((c, a) => use(c).edit(s(a.path), s(a.root), c.seat, a.update as Uint8Array)),
    "docs.aware": wrap(
      async (c, a) => (await use(c).aware(s(a.path), s(a.root), c.seat, a.update as Uint8Array), null),
    ),
    "docs.hold": wrap((c, a) => use(c).hold(s(a.path), s(a.root), c.seat, s(a.how))),
    "docs.state": wrap((c, a) => use(c).state(s(a.path), s(a.root))),
    "docs.view": wrap((c, a) => use(c).view(s(a.path), s(a.root), a.channel ?? null)),
    "docs.put": wrap((c, a) => use(c).put(s(a.path), s(a.root), s(a.seen), s(a.wanted), a.by, s(a.how))),
    "docs.save": wrap((c, a) => use(c).save(s(a.path), s(a.root))),
    "docs.settle": wrap((c, a) =>
      use(c).settle(s(a.path), s(a.root), s(a.conflict), s(a.take), opt(a.text), opt(a.theirs), opt(a.mine)),
    ),
    "docs.clear_zone": wrap((c, a) => use(c).clearZone(s(a.path), s(a.root))),
    "docs.branches": () => [], // agent branches were removed: none (definition.py)
    "docs.approve": noBranch,
    "docs.decide": noBranch,
    "docs.changes": wrap(async (c, a) => {
      use(c);
      const got = await changesOf(
        needs,
        (c.instance as { gatherer: string }).gatherer,
        s(a.channel),
        s(a.path),
        a.since,
        a.cwd,
      );
      if (onlyError(got)) throw new AppError(String(got.error), 502);
      return got;
    }),
    "docs.writers": wrap((c, a) => {
      use(c);
      if (!agents) throw new AppError("this platform reaches no agents", 404);
      return agents.call("writers", { directories: a.dirs, since: a.since });
    }),
    "edits.check": wrap(async (c, a) => {
      const caller = a.caller && typeof a.caller === "object" && !Array.isArray(a.caller) ? (a.caller as Row) : {};
      const group = c.instance ? c.instance.gatherer : "";
      const channel = typeof caller.channel === "string" ? caller.channel : "";
      if (!channel || !group) return null; // (the user's own change, from a panel: no agent's guard holds it)
      if (typeof caller.gatherer === "string" && caller.gatherer && caller.gatherer !== group)
        throw new AppError(`${channel}: an agent of ${caller.gatherer}, not of this instance's group`, 403);
      try {
        return (await needs.guard(group, channel, s(a.path))) ?? null;
      } catch {
        return null; // (as /api/apps/guard: a guard that fails to say lets the change be)
      }
    }),
  };
}
