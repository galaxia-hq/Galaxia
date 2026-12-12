// What the Chat view's turn list draws from (ChatFeed: what the pane's card hands it at each draw, and what Chat keeps of
// the actor itself) and what it calls of the card around it (TurnsHost: made by host.ts from Chat's host, link.ts). What
// it shows of the conversation is the server's view of it (ChatView: chat_view.py's, agents.view's `chat`,
// application_layer/server/CHAT_VIEW.md) -- the turns, the latest's state, what waits, made from one read -- and the
// page's own sends the view does not have yet; the actor as the home lists it (agents.view's `actor`: data.ts).
import type { Actor, ChatView, Files, Home } from "../core/api/types";
import type { CardsHost } from "./asking/Cards";
import type { AppMessage, AppSender, Notice } from "./notice";
import type { PaneActsProps } from "./side/PaneActs";

// What the server sends of the conversation, as generated from its schema (core/api/types.ts): a turn and its parts,
// its files and commands (/api/files), the actor (the home's), Chat's view (the stream's `chat`).
export type {
  Actor,
  Artifact,
  CallRun,
  ChatView,
  Command,
  Current,
  Opening,
  Reply,
  Sender,
  SentMessage,
  Stopped,
  Turn,
  TurnFile,
  UserMessage,
  Waits,
} from "../core/api/types";

/** The harnesses' facts, as the home has them (data.py's `harness_info`, and the one a session that names none runs on):
 * all Chat reads of the home but its actors. agents.view's {harnesses} ({info, default}), as Chat keeps them. */
export type Harnesses = Pick<Home, "harness_info" | "harness_default"> & Partial<Pick<Home, "harnesses">>;

/** Chat's backend's `chat/<agent>/files`: the actor's turns, and the one shown (`turn`, its index) -- the latest, unless
 * one is picked -- with its files and commands. */
export type FilesData = Files;

/** A message sent from this page's box (features/chat/chat.js's send), by its id: shown until the view has it. */
export interface MySend {
  cid: string;
  text: string;
  /** when it was sent, in the page's milliseconds */
  at: number;
}

/** What the turn list draws from: what the page hands it at each draw for the actor given (`PageFeed`:
 * features/chat/files-view.js's talkFeed), with what Chat keeps of the actor itself (actors.ts: what was sent from here,
 * the turn picked, the Esc sent), as ChatMain.tsx reads it. */
export interface ChatFeed {
  /** the actor's key (its gatherer and channel) and its gatherer */
  key: string;
  gatherer: string;
  /** the pane's files feed for the actor (its record's `files`): the turn list's folds start over with a new one */
  files: object;
  /** the files of the turn shown (files.ts), as the page has them; null before they have come */
  data: FilesData | null;
  /** the turn picked, or null: the latest, followed */
  picked: number | null;
  /** the harnesses' facts (data.ts's harnessesOf) */
  home: Harnesses | null;
  info: Actor;
  session: { status?: string };
  /** the server's view of the conversation (the stream's `chat`); null until it has come for this actor */
  view: ChatView | null;
  writable: boolean;
  held: string;
  /** sent from here, and not in the view yet */
  mine: MySend[];
  /** Esc sent for this actor lately */
  interrupting: boolean;
  /** Esc would interrupt it */
  canInterrupt: boolean;
  /** the page is a snapshot (no files); the page streams (Chat waits for the stream's view) */
  snapshot: boolean;
  streaming: boolean;
  /** the actor runs, as the list has it (its commands under way drawn running) */
  running: boolean;
  /** the Details panel open beside the conversation: a file picked has less room beside it */
  details: boolean;
  /** the actor's directory, its files' paths read from there */
  cwd: string;
  /** the setting "Chat's earlier turns": messages only, or whole */
  earlierTurns: string;
  /** a Terminal view to send the reader to */
  terminalView: boolean;
  /** the view opened afresh: the turn shown brought into view again */
  afresh: boolean;
}

/** What the page hands Chat for an actor at each draw: all it draws from but what Chat keeps of the actor itself. */
export type PageFeed = Omit<ChatFeed, "mine" | "picked" | "interrupting" | "canInterrupt">;

/** What the turn list calls of the card around it (host.ts makes it from Chat's host); and the cards under it
 * (asking/Cards.tsx). */
export interface TurnsHost extends CardsHost {
  /** how the actor at work is drawn: "acting" (its stage) or "simple" (the setting) */
  avatarMode(): string;
  /** an actor's face, small, in its frame (a coordinator agent's in a hexagon); none, the coordinator agents' icon */
  crewFace(a: Actor | null): Node;
  /** a message an app wrote with its own block (a Browser's), as the app draws it; null for any other */
  appWords(text: string): Node | null;
  /** (1.10) an app's own message (a Sender of `from` "app") as its notice: by the kinds its manifest declares */
  appNotice(sender: AppSender): Notice;
  /** (1.11) an app's message, by the shape its kind declares (notice.ts's appMessageOf) */
  appMessage(sender: AppSender): AppMessage;
  /** the actors of group `group` as the list shows them (null: of every group): who a message between actors names */
  actors(group: string | null): Actor[];
  /** a message's words as matched with one stored, and whether two say the same */
  typedAs(text: string): string;
  sameWords(a: string, b: string): boolean;
  /** the key that opens beside: ⌘ or Ctrl */
  beside: string;
  /** the head of the pane showing `actor`, put in the bar on top of the conversation with a panel open above the panes;
   * null: none */
  paneActs(actor: string): PaneActsProps | null;
  /** a turn picked, brought into view: null, the latest */
  setFilesTurn(actor: string, n: number | null): Promise<unknown>;
}

/** A message between actors, a watch's news, an app's own message, or a prompt the agent scheduled for itself as it
 * fired ("schedule": its `id` the task's), as its bubble draws it: who it is from (the view's `sender`, Bubble.tsx's
 * `envelopeOf`). */
export interface Envelope {
  from: "coordinator" | "actor" | "update" | "app" | "schedule";
  id: string | null;
  name: string | null;
  /** a coordinator agent's: the node it is over, as its messages name it ("everything", "making_ag/Editor") */
  over?: string | null;
  text: string;
  how?: string;
  watch?: number;
  /** (1.10) an app's: which of the messages its manifest declares, and its data */
  kind?: string | null;
  fields?: Record<string, unknown> | null;
  /** (1.11) an app's: its words the user's own, which the app carries */
  by_user?: boolean;
}
