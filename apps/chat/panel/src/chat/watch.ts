// What Chat shows of each actor it draws, followed through the page's `galaxia` alone (core/features/galaxia.ts: DESIGN.md,
// "The end", step 4), as Chat's panel will follow its agent: the system tier's agents.view, one stream for each actor a
// pane shows -- its conversation as the server's view of it (`chat`), the actor as the home lists it (`actor`), and the
// harnesses' facts (`harnesses`) -- at once and as each changes. Not the page's own stream (features/page/stream.ts),
// which carries the home. Each item kept (data.ts) and drawn: Chat's frame draws itself as its view comes (ChatMain.tsx);
// the rest of the card is drawn with the pane (the host's `redraw`).
//
// A stream is opened as Chat is drawn for an actor (`follow`, from the card: chat.ts) and let go of once no pane shows
// the actor (`settle`, after the draw); none while the page is not live (paused: its streams closed, as the page's are;
// or a snapshot, no server). One the dashboard ends (restarting: the connection gone) is opened again a second later, as
// the Terminal's is, from all of it: a new stream starts with the whole view.
import type { GalaxiaStream } from "@galaxia/protocol";
import { galaxia } from "../core/features";
import { parse } from "../core/model/keys";
import { useChatData } from "./data";
import { takeChatView } from "./files-view";
import { P } from "./link";
import type { Actor, Harnesses } from "./types";

/** How long after its stream goes an actor shown is followed again. */
export const AGAIN_MS = 1000;

/** What agents.view sends: each item one of these. */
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

const followed = new Map<string, GalaxiaStream<ViewItem>>();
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
  const s = galaxia.system.agents.view(id, { group, actor: true, detail: true }) as GalaxiaStream<ViewItem>;
  followed.set(actor, s);
  s.on((item) => {
    if (followed.get(actor) !== s) return;
    // the page paused since, or no pane shows the actor now (its panes closed, no draw since): let go of, not drawn
    if (!P().live() || !P().shownActors().includes(actor)) settle();
    else takeItem(actor, item);
  });
  void s.done.then((error) => {
    if (followed.get(actor) !== s) return; // let go of here
    followed.delete(actor);
    // ended by the dashboard (gone: restarting), not refused: followed again, if it is still shown
    if (!error || (error as { kind?: string }).kind === "gone")
      setTimeout(() => {
        if (!followed.has(actor) && P().live() && P().shownActors().includes(actor)) open(actor);
      }, AGAIN_MS);
  });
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
  for (const [actor, s] of followed)
    if (!shown.has(actor)) {
      followed.delete(actor);
      s.close();
    }
}

/** The actor read once now, the page not live (paused): its view and record as they are, after the reader's own action
 * (a message sent, a question answered), as the page reads its home again then. */
export function readOnce(actor: string): Promise<void> {
  if (followed.has(actor)) return Promise.resolve();
  const { group, id } = parse(actor);
  const s = galaxia.system.agents.view(id, { group, actor: true }) as GalaxiaStream<ViewItem>;
  const got = new Set<string>();
  return new Promise<void>((done) => {
    s.on((item) => {
      takeItem(actor, item);
      for (const k of Object.keys(item)) got.add(k);
      if (got.has("chat") && got.has("actor")) {
        s.close();
        done();
      }
    });
    void s.done.then(() => done());
  });
}
