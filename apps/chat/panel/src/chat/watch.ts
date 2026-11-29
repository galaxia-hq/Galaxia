// What Chat shows of each actor it draws, followed through the page's `galaxia` alone (core/features/galaxia.ts: DESIGN.md,
// "The end", step 4): two streams for each actor a pane shows, at once and as each changes -- its conversation as Chat's
// backend makes its view of it (`chat`: apps/chat/backend's view, of the agent's events: `chat/<agent>/watch`, frames
// over the panel's own connection, galaxia.stream), and the system tier's agents.view for the actor as the home lists
// it (`actor`), the harnesses' facts (`harnesses`) and what ag recorded of it (`detail`). Not the page's own stream
// (features/page/stream.ts), which carries the home. Each item kept (data.ts) and drawn: Chat's frame draws itself as
// its view comes (ChatMain.tsx); the rest of the card is drawn with the pane (the host's `redraw`).
//
// The streams are opened as Chat is drawn for an actor (`follow`, from the card: chat.ts) and let go of once no pane
// shows the actor (`settle`, after the draw); none while the page is not live (paused: its streams closed, as the
// page's are; or a snapshot, no server). One the platform ends (restarting: the connection gone) is opened again a
// second later, as the Terminal's is, from all of it: a new stream starts with the whole view.
import type { GalaxiaStream } from "@galaxia/protocol";
import { galaxia } from "../core/features";
import { parse } from "../core/model/keys";
import { useChatData } from "./data";
import { takeChatView } from "./files-view";
import { P } from "./link";
import type { Actor, Harnesses } from "./types";

/** How long after its stream goes an actor shown is followed again. */
export const AGAIN_MS = 1000;

/** What agents.view sends, each item one of these -- and Chat's backend its view (`chat`). */
export interface ViewItem {
  chat?: unknown;
  actor?: Actor | null;
  harnesses?: { info?: Harnesses["harness_info"]; default?: Harnesses["harness_default"]; terminals?: boolean };
  /** what ag recorded of the agent (agents.detail's): Details' and the Messages view's -- one stream for both */
  detail?: unknown;
}

/** Where an actor's detail goes as it comes (the frame's: frame/data.ts's detailCame). */
let detailTo: (actor: string, detail: unknown) => void = () => {};
export function onDetail(fn: (actor: string, detail: unknown) => void): void {
  detailTo = fn;
}
/** Where the harnesses' facts go as they come, beside Chat's own copy (the frame's: whether terminals run here). */
let harnessesTo: (h: NonNullable<ViewItem["harnesses"]>) => void = () => {};
export function onHarnesses(fn: (h: NonNullable<ViewItem["harnesses"]>) => void): void {
  harnessesTo = fn;
}

/** A frame of a backend's stream (galaxia.stream's): its head, and its bytes (none here). */
interface GalaxiaFrame {
  head: Record<string, unknown>;
  data: Uint8Array | null;
}

/** An actor followed: its agents.view stream, and its view's from Chat's backend. */
interface Followed {
  actor: GalaxiaStream<ViewItem>;
  chat: GalaxiaStream<GalaxiaFrame>;
}
const followed = new Map<string, Followed>();
const enc = encodeURIComponent;

/** The actor's conversation as Chat's backend makes its view of it: at once and as it changes (frames, each {view}). */
const chatStream = (group: string, id: string): GalaxiaStream<GalaxiaFrame> =>
  galaxia.stream(`chat/${enc(id)}/watch`, { group }) as unknown as GalaxiaStream<GalaxiaFrame>;
let settling = false,
  drawing = false;

/** The actors followed now, by their keys (for tests). */
export const followedNow = (): string[] => [...followed.keys()];

/** The pane drawn again with what came, once for what came together. */
function drawSoon(): void {
  if (drawing) return;
  drawing = true;
  queueMicrotask(() => {
    drawing = false;
    P().redraw();
  });
}

/** An item of the actor's stream, kept and drawn. */
export function takeItem(actor: string, item: ViewItem): void {
  const data = useChatData.getState();
  if ("actor" in item) {
    const a = item.actor ? { ...item.actor, key: actor } : null; // keyed, as the page's list keys its own
    data.list(actor, a as Actor | null);
  }
  if (item.harnesses) {
    const facts = { harness_info: item.harnesses.info ?? {}, harness_default: item.harnesses.default ?? "" };
    // (counted only as they change: every pane is drawn again when they do)
    if (JSON.stringify(facts) !== JSON.stringify(data.harnesses))
      useChatData.setState((st) => ({ harnesses: facts, harnessesSeq: st.harnessesSeq + 1 }));
    harnessesTo(item.harnesses);
  }
  if (item.detail) detailTo(actor, item.detail);
  if ("chat" in item) {
    const { group, id } = parse(actor);
    takeChatView(group, id, item.chat);
  }
  drawSoon();
}

/** The actor (its key) followed, if it is not and the page is live. */
export function follow(actor: string): void {
  const page = P();
  if (!followed.has(actor) && page.live()) open(actor);
  settleSoon();
}

function open(actor: string): void {
  const { group, id } = parse(actor);
  // (its detail too: Details' and the Messages view's, one stream for both)
  const f: Followed = {
    actor: galaxia.system.agents.view(id, { group, actor: true, detail: true, chat: false }) as GalaxiaStream<ViewItem>,
    chat: chatStream(group, id),
  };
  followed.set(actor, f);
  const take = (item: ViewItem) => {
    if (followed.get(actor) !== f) return;
    // the page paused since, or no pane shows the actor now (its panes closed, no draw since): let go of, not drawn
    if (!P().live() || !P().shownActors().includes(actor)) settle();
    else takeItem(actor, item);
  };
  f.actor.on(take);
  f.chat.on((frame) => {
    if (frame.head && "view" in frame.head) take({ chat: frame.head.view });
  });
  const ended = (error: unknown) => {
    if (followed.get(actor) !== f) return; // let go of here
    followed.delete(actor);
    f.actor.close();
    f.chat.close();
    // ended by the platform (gone: restarting), not refused: followed again, if it is still shown
    if (!error || (error as { kind?: string }).kind === "gone")
      setTimeout(() => {
        if (!followed.has(actor) && P().live() && P().shownActors().includes(actor)) open(actor);
      }, AGAIN_MS);
  };
  void f.actor.done.then(ended);
  void f.chat.done.then(ended);
}

/** The actors no pane shows let go of (every one, the page not live): after the draw that showed the others. */
function settleSoon(): void {
  if (settling) return;
  settling = true;
  queueMicrotask(() => {
    settling = false;
    settle();
  });
}

export function settle(): void {
  const page = P(),
    shown = new Set(page.live() ? page.shownActors() : []);
  for (const [actor, f] of followed)
    if (!shown.has(actor)) {
      followed.delete(actor);
      f.actor.close();
      f.chat.close();
    }
}

/** The actor read once now, the page not live (paused): its view and record as they are, after the reader's own action
 * (a message sent, a question answered), as the page reads its home again then. */
export function readOnce(actor: string): Promise<void> {
  if (followed.has(actor)) return Promise.resolve();
  const { group, id } = parse(actor);
  const s = galaxia.system.agents.view(id, { group, actor: true, chat: false }) as GalaxiaStream<ViewItem>;
  const record = new Promise<void>((done) => {
    s.on((item) => {
      takeItem(actor, item);
      if ("actor" in item) {
        s.close();
        done();
      }
    });
    void s.done.then(() => done());
  });
  const view = galaxia
    .request(`chat/${enc(id)}`, undefined, { query: { group } })
    .then((v) => takeItem(actor, { chat: v }))
    .catch(() => {});
  return Promise.all([record, view]).then(() => {});
}
