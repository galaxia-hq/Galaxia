// A turn's files and commands (Chat's backend's, `chat/<agent>/files`: view/files.ts): fetched on demand and
// kept by the actor and the turn (TanStack Query, a client of Chat's own), as the conversation's turns come on Chat's
// stream (data.ts). The latest turn's are fetched again only once the stream's view says the turns moved on since they
// were (`stampOf`): not at every message of the stream -- the home's, every few seconds while anything runs anywhere, the
// actor's calls -- as they were. An earlier turn's, once: it is over. Kept a while after its actor is shown no more, so
// one shown again is drawn at once.
import { QueryClient } from "@tanstack/react-query";
import { galaxia } from "../core/features";
import { key } from "../core/model/keys";
import { stampOf } from "./data";
import { whole } from "./earlier";
import type { Source } from "./side/FileView";
import type { FilesData } from "./types";

/** How long files no view reads are kept: an actor shown again a while later is drawn at once from them. */
export const KEPT_MS = 30 * 60_000;

/** Chat's own cache of the files: fresh until Chat says otherwise (from what its stream says), kept KEPT_MS unread. */
export const filesClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: Infinity,
      gcTime: KEPT_MS,
      retry: false, // Chat says a failed load, and the stream's next change loads it again
      refetchOnWindowFocus: false,
      refetchOnReconnect: false,
    },
  },
});

/** Which files: the actor's, its turn's (null: the latest), with paths read from its directory; an earlier turn's by
 * its row too, so the same index of other turns (one taken back since) is not taken for it. */
export interface FilesOf {
  gatherer: string;
  channel: string;
  turn: number | null;
  row?: number | null;
  cwd: string;
}

export const filesKey = (f: FilesOf) =>
  ["files", f.gatherer, f.channel, f.cwd, f.turn ?? "latest", f.turn === null ? null : (f.row ?? null)] as const;

const idOf = (f: FilesOf) => filesKey(f).join("\u0000");

/** A gatherer with no database yet (none before its first call): no turns. */
const NONE: FilesData = { turns: [], turn: null, files: [], commands: [], home: "" };

async function fetchFiles(f: FilesOf): Promise<FilesData> {
  const got = await galaxia.request<FilesData | { error: string }>(
    `chat/${encodeURIComponent(f.channel)}/files`,
    undefined,
    {
      query: { group: f.gatherer, ...(f.turn === null ? {} : { turn: f.turn }), cwd: f.cwd },
    },
  );
  // its latest turns alone: every one by its number, those before as fetched, else stubs (earlier.ts)
  if (!("error" in got)) return { ...got, turns: whole(key(f.gatherer, f.channel), got.turns, got.turns_from) };
  if (got.error.startsWith("no database")) return NONE;
  throw new Error(got.error);
}

/** By each latest turn's files: the stamp of the turns they are known to be current for -- what the files fetched had,
 * or the view's they were fetched again for. */
const current = new Map<string, string>();
const flying = new Map<string, Promise<FilesData>>(),
  queued = new Map<string, Promise<FilesData>>();

/** Fetched now: one fetch at a time for each, and at most one more after it for all that asked meanwhile -- not one
 * each, which would pile up while one is held up (the browser's connections all taken by streams). */
function fetchNow(f: FilesOf): Promise<FilesData> {
  const id = idOf(f),
    now = flying.get(id);
  if (now) {
    let next = queued.get(id);
    if (!next) {
      next = now
        .catch(() => undefined)
        .then(() => {
          queued.delete(id);
          return fetchNow(f);
        });
      queued.set(id, next);
    }
    return next;
  }
  const got = filesClient
    .fetchQuery({ queryKey: filesKey(f), queryFn: () => fetchFiles(f), staleTime: 0 })
    .then((fetched) => {
      // as kept: the object kept before, if what came is the same (the query's structural sharing)
      const d = filesClient.getQueryData<FilesData>(filesKey(f)) ?? fetched;
      if (f.turn === null) current.set(id, stampOf(d.turns));
      return d;
    })
    .finally(() => flying.delete(id));
  flying.set(id, got);
  return got;
}

/**
 * The files of `f`, as kept -- fetched if none are, or if `fresh` (the page not streaming: nothing says when they
 * move on), or (the latest turn's) if the stream's view has turns (`stamp`, data.ts's stampOf) they were not fetched
 * for.
 */
export function loadFiles(f: FilesOf, { fresh = false, stamp }: { fresh?: boolean; stamp?: string } = {}) {
  const id = idOf(f),
    kept = filesClient.getQueryData<FilesData>(filesKey(f));
  const behind = f.turn === null && stamp !== undefined && current.get(id) !== stamp;
  if (kept && !fresh && !behind) return Promise.resolve(kept);
  if (behind) current.set(id, stamp);
  return fetchNow(f);
}

/** The files of `f` as kept; undefined if none are. */
export const keptFiles = (f: FilesOf): FilesData | undefined => filesClient.getQueryData<FilesData>(filesKey(f));

const seqs = new WeakMap<FilesData, number>();
let seq = 0;
/** Which files these are, as a number: the same for the same data -- fetched again unchanged, the query keeps the
 * object it had (its structural sharing) -- so the page's change checks compare it, not what the files hold. */
export function filesSeq(d: FilesData | null): number {
  if (!d) return 0;
  let n = seqs.get(d);
  if (n === undefined) seqs.set(d, (n = ++seq));
  return n;
}

/** One file of a turn's files, whole: each call that touched it with its lines (Chat's backend's `chat/<agent>/file`),
 * which the list leaves out -- fetched as the file is opened (side/FileView.tsx); null where its turn's files no longer
 * hold it. */
export async function fileLines(f: FilesOf, path: string): Promise<Source[] | null> {
  const got = await galaxia.request<{ sources: Source[] | null } | { error: string }>(
    `chat/${encodeURIComponent(f.channel)}/file`,
    undefined,
    { query: { group: f.gatherer, ...(f.turn === null ? {} : { turn: f.turn }), cwd: f.cwd, path } },
  );
  if ("error" in got) throw new Error(got.error);
  return got.sources;
}
