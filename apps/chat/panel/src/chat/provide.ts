// What Chat does for the other features (core/features/chat.ts): filled as the page starts (app/start.ts), before any
// feature starts. Chat's own types are its reading of the same panes and actors: handed over as the page's.
import { chat as chatPart, provide, type ChatFeed } from "../core/features";
import type { PageActor, Pane as PagePane } from "../core/page/types";
import * as chat from "./chat";
import { ownBox } from "./Composer";
import * as drafts from "./drafts";
import * as files from "./files-view";
import type { Pane } from "./link";
import * as ownViews from "./own-views";
import { key } from "../core/model/keys";
import { recordSeq, useChatData, viewCame } from "./data";
import * as chatStore from "./store";
import type { Actor } from "./types";
import * as views from "./views";

const asChat = (p: PagePane) => p as unknown as Pane;
const actorOf = (a: PageActor | Record<string, never> | null) => a as unknown as Actor;

/** A feed, what it draws from with the actor as Chat's stream lists it last, and the harnesses' facts as a stream sent
 * them last (whether it can be messaged here: those may come after its view): the pane drawn again when either changes. */
export const withRecord = (feed: views.FeedDef): views.FeedDef => ({
  ...feed,
  signature: (p) => [
    feed.signature ? feed.signature(p) : null,
    p.g && p.c ? recordSeq(key(p.g, p.c)) : 0,
    useChatData.getState().harnessesSeq,
  ],
});

export function provideChat(): void {
  provide(chatPart, {
    get CHAT_VIEWS() {
      return views.CHAT_VIEWS;
    },
    chatView: (p) => views.chatView(asChat(p)),
    setChatView: (p, id) => views.setChatView(asChat(p), id),
    chatFeed: (p) => withRecord(views.chatFeed(asChat(p))) as unknown as ChatFeed, // (its pane Chat's)
    // (a view added by another feature is drawn for the page's pane and actor: the same as Chat's)
    addView: (view) => views.addChatView(view as unknown as views.ChatViewDef),
    addFeed: (name, feed) => {
      views.CHAT_FEEDS[name] = feed as unknown as views.FeedDef;
    },
    chatCard: (p, info) => chat.chatCard(asChat(p), actorOf(info)),
    chatAtEnd: (p) => chat.chatAtEnd(asChat(p)),
    chatToEnd: (p) => chat.chatToEnd(asChat(p)),
    linesDue: (p) => files.linesDue(asChat(p)),
    interrupt: (p, info) => files.interrupt(asChat(p), actorOf(info)),
    viewCame: (actor) => viewCame(actor),
    opened: (a) => files.opened(actorOf(a)),
    clearFlips: () => chatStore.clearFlips(),
    drafts: () => drafts.drafts(),
    keepDraft: (actor, text) => drafts.keepDraft(actor, text),
    ownBox,
    loadOwnViews: () => ownViews.loadOwnViews(),
    readOnlyWhy: () => chat.readOnlyWhy(),
  });
}
