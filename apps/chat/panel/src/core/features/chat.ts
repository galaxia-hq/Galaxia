// Chat and the views of a pane (features/chat/): what the other features ask of it -- the views, each pane's card, what
// Chat keeps of each actor -- and the views and feeds other features add among its own (the Terminal, History).
import type { Pane, PageActor } from "../page/types";

/** A view a pane can show, as the others read it. */
export interface ChatViewDef {
  id: string;
  name: string;
  feed: string;
  description?: string;
  icon?: string;
  /** listed in Details, beside the head's views */
  more?: boolean;
}

/** What a view draws from: loaded for a pane's actor, and what of it is drawn, as one value. */
export interface ChatFeed {
  load(p: Pane): Promise<unknown>;
  signature?(p: Pane): unknown;
}

/** A view another feature adds among the panes' views (Chat's views.ts says what a view is): drawn for an actor, by its
 * key, as the home has it (`held`: why it cannot be messaged here, or ""). */
export interface AddedView {
  id: string;
  name: string;
  feed: string;
  frame: string;
  icon: string;
  description: string;
  chat?: false;
  render(): Node[];
  mount(ctx: { actor: string; info: PageActor; held: string }): Node;
  composer?(): Node[];
}

/** A feed another feature adds: what it has for a pane's actor. */
export interface AddedFeed {
  load(p: Pane): Promise<unknown>;
  data(p: Pane): { items: unknown[]; pending: unknown[]; earlier: boolean } | null;
  signature(p: Pane): unknown;
}

export interface Chat {
  /** every view, by its id; the one a pane shows; another shown in it */
  readonly CHAT_VIEWS: Map<string, ChatViewDef>;
  chatView(p: Pane): ChatViewDef;
  setChatView(p: Pane, id: string): unknown;
  /** what a pane's view draws from */
  chatFeed(p: Pane): ChatFeed;
  /** a view or a feed added among the panes' */
  addView(view: AddedView): void;
  addFeed(name: string, feed: AddedFeed): void;
  /** a pane's chat card: its view, frame and message box */
  chatCard(p: Pane, info: PageActor | Record<string, never>): Node;
  chatAtEnd(p: Pane): boolean;
  chatToEnd(p: Pane): void;
  /** whether a minimized pane's last lines have yet to come (what they are drawn from, not come nor failed): its strip
   * not drawn till then */
  linesDue(p: Pane): boolean;
  /** Esc for a pane's actor: its turn interrupted, or what it asks dismissed; whether it was taken */
  interrupt(p: Pane, info: PageActor | null): boolean;
  /** settled once what Chat shows of the actor (its key) has come -- on Chat's own stream of it -- and is drawn */
  viewCame(actor: string): Promise<void>;
  /** whether the actor's harness opened a turn the page shows before ag stored it */
  opened(a: PageActor | null): boolean;
  /** the turns flipped against the setting "Chat's earlier turns", started over */
  clearFlips(): void;
  /** what was typed in each actor's box and not sent, and one kept */
  drafts(): Record<string, string>;
  keepDraft(actor: string | null | undefined, text: string): void;
  /** the Chat view's own message box (React's), which keeps its draft itself */
  ownBox(n: EventTarget | null): boolean;
  /** the reader's own views, from Chat's data folder's views/ (<home>/galaxia/apps/chat/data/views/) */
  loadOwnViews(): unknown;
  /** why an actor cannot be messaged from here, said as everywhere */
  readOnlyWhy(): string;
}

export const chat = {} as Chat;
