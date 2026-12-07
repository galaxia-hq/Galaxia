// The pane's data and its draws (the page's features/page/data.ts, for the panel's one pane): what ag recorded of the
// actor's calls (`agent`: Chat's own stream's detail, chat/watch.ts) and the feed its view draws from, loaded; and the
// pane drawn from them, only where what it draws from changed (`render`).
import { failed } from "../core/api/types";
import { parse as parseKey } from "../core/model/keys";
import { signature } from "../core/page/dom";
import type { AgentCalls, Pane } from "../core/page/types";
import { opened } from "../chat/files-view";
import { chatFeed, chatView } from "../chat/views";
import { useEvents } from "../details/events";
import { counted } from "../details/model";
import { detailsShown } from "../details/mount";
import { loadContext, pickedFor, shownRead, usePicked } from "../details/store";
import { txSignature, useTxFeed } from "../transcript/data";
import { statusOf } from "./words";
import { chatMin } from "./mini";
import { drawPane } from "./main-view";
import { tellOpened } from "./opened";
import { drawWho } from "./head";
import { allPanes, paneInfo, paneKey, paneSel, forChat } from "./pane";
import { frameState } from "./ui";

/** What ag recorded of the pane's actor's calls, as Chat's stream brings it (its detail): its first waited for, at most
 * FIRST_MS, as the page waited for Details' follow. Followed only while it is wanted (`wantsDetail`, chat/watch.ts): a
 * read of the agent service's each time the agent changes. */
const FIRST_MS = 1500;
const details = new Map<string, AgentCalls>();
const waiting = new Map<string, ((got: AgentCalls | null) => void)[]>();
/** The panes whose actor's detail is waited for now (by its load's number): Details says "Loading…" meanwhile. */
const loading = new WeakMap<Pane, number>();

/** The views that draw nothing from the actor's detail: Chat's, the Transcript, the terminal. */
const NO_DETAIL = new Set(["files", "transcript", "terminal"]);
/** Whether the actor's detail is wanted: a pane of it shows Details, or a view that may draw from it (Messages, a
 * reader's own view). */
export const wantsDetail = (actor: string): boolean =>
  allPanes().some((p) => paneKey(p) === actor && (p.details || !NO_DETAIL.has(chatView(forChat(p)).id)));
/** Whether the pane's actor's detail is waited for, none yet. */
export const agentLoading = (p: Pane): boolean => !p.agent && loading.has(p);

/** The actor's detail come (Chat's stream: agents.view's {detail}): kept, given to its pane, drawn. Null: let go of, no
 * longer kept up to date -- forgotten, so that none is drawn stale once it is wanted again. */
export function detailCame(actor: string, got: AgentCalls | null): void {
  if (!got) {
    details.delete(actor);
    if (!wantsDetail(actor)) for (const p of allPanes()) if (paneKey(p) === actor) p.agent = null;
    return;
  }
  details.set(actor, got);
  for (const w of waiting.get(actor)?.splice(0) || []) w(got);
  const p = allPanes().find((q) => paneKey(q) === actor);
  if (p) void takeAgent(got, p).then(() => render());
}
/** The actor's detail: the newest come, else the first once it comes -- null if none comes in FIRST_MS. */
function detailOf(actor: string): Promise<AgentCalls | null> {
  const have = details.get(actor);
  if (have) return Promise.resolve(have);
  return new Promise((done) => {
    const list = waiting.get(actor) || [];
    waiting.set(actor, list);
    const answer = (got: AgentCalls | null) => {
      clearTimeout(timer);
      done(got);
    };
    const timer = setTimeout(() => {
      waiting.set(
        actor,
        (waiting.get(actor) || []).filter((w) => w !== answer),
      );
      done(null);
    }, FIRST_MS);
    list.push(answer);
  });
}

/** What ag recorded of the calls of the pane's actor, loaded: the newest of Chat's stream's, its first waited for --
 * none while it is not wanted (not followed then). Marked as waited for at once, before its first await: a draw of the
 * pane right after says "Loading…" in Details, not that there is none. */
export async function loadAgent(p: Pane): Promise<void> {
  const sel = paneSel(p);
  if (!sel || !wantsDetail(paneKey(p) as string)) return;
  const [g, c] = sel;
  const n = (loading.get(p) || 0) + 1;
  loading.set(p, n);
  try {
    const got = await detailOf(paneKey(p) as string);
    if (p.g !== g || p.c !== c) return; // another given it meanwhile: not it
    await takeAgent(got, p);
  } finally {
    if (loading.get(p) === n) loading.delete(p);
  }
}
/** The pane's actor's calls: their counts, and the context of the call Details shows (the latest's, unless one is
 * picked), fetched before it is drawn. */
export async function takeAgent(agent: AgentCalls | null, p: Pane): Promise<void> {
  p.agent = agent;
  p.agentVersion = (p.agentVersion || 0) + 1;
  const calls = agent && !failed(agent) ? agent : null; // ({error}: no calls)
  const reads = (calls && calls.reads) || [];
  counted(reads as Parameters<typeof counted>[0]);
  const actor = paneKey(p);
  if (!actor) return;
  detailsShown([actor]);
  if (reads.length)
    await loadContext(
      parseKey(actor).group,
      shownRead(calls as Parameters<typeof shownRead>[0], pickedFor(usePicked.getState(), actor)),
    ).catch(() => {}); // (not read -- the panel's connection gone, a reload: Details asks for it as it draws it)
}
/** What the pane shows, loaded: the feed its view draws from, for its actor. */
export async function loadChat(p: Pane | null = allPanes()[0] || null): Promise<void> {
  if (!p || !p.c) return;
  try {
    await chatFeed(forChat(p)).load(forChat(p));
  } catch {
    /* no database yet: the gatherer is made on the first call */
  }
}

// What the pane's view draws from: drawn again only when it changed. Its actor's state among it -- its status, what it
// waits on, why it stopped, what runs in the background.
const txSignatureNow = (p: Pane) =>
  chatView(forChat(p)).feed === "transcript" ? txSignature(useTxFeed.getState().feed) : null;
export const mainSignature = (p: Pane): string => {
  const info = paneInfo(p),
    events = useEvents.getState().feed,
    feed = chatFeed(forChat(p));
  return signature([
    paneSel(p),
    p.agentVersion,
    info && info.session,
    info && [info.chattable, info.holder],
    info && [
      statusOf(info)[0],
      info.failing,
      info.stopped,
      info.asking,
      info.answer,
      (info.background || []).map((t) => t.id),
      info.taken_back,
    ],
    info && info.avatar_hello,
    events && [events.key, events.last_row, events.pending],
    txSignatureNow(p),
    chatView(forChat(p)).id,
    feed.signature ? feed.signature(forChat(p)) : null,
    p.details,
    chatMin(p),
    frameState.minimizable,
    !!opened(info as never),
  ]);
};

// Draw what changed since the last draw (everything, for what the reader asked for).
export function render(userAction = false): void {
  for (const p of allPanes()) {
    if (userAction || mainSignature(p) !== p.drawn.main) drawPane(p, true);
    else tellOpened(p); // (drawn as it was: its turn opened or not, told as it comes all the same)
    drawWho(p);
  }
}
