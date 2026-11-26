// The page's modules, in the order its one script had them (page.html's, before the split into frontend/:
// application_layer/server/DESIGN.md), so their styles cascade as they did: the Apps page's, the apps' panels' and the work area's
// first, then the page's own (styles.ts), then each feature's as its module loads. The page's state
// (core/page/state.ts) is the one module that runs as it loads. App.tsx imports this module first, and main.tsx imports
// App first, so they load in this order still. Then, once the App is drawn (startPage, from its effect): each feature's
// part of the page's core filled -- what it does for the others (core/features/, each feature's provide.ts) -- and what
// the list, Chat and the layout take of the others besides handed down (./links/); then each module started (its
// start(): its listeners, what it sets up and draws at once) in the order the script ran, once every module is there to
// be called; then ag's own settings.
import "../features/apps/catalog";
import "../features/apps/host";
import "../features/layout/work";
import { pageGalaxia } from "../core/api/galaxia";
import { stream } from "../core/api/stream";
import { galaxia, provide } from "../core/features";
import { markdown } from "@galaxia/ui/md";
import "../styles";
import "../core/page/state";
import "../core/page/helpers";
import { start as startPageCode } from "../core/page/code";
import { start as startLostPress } from "../core/page/lost-press";
import { start as startPageData } from "../features/page/data";
import { mountAgSettings } from "../features/settings/panel";
import { start as startListSeen } from "../features/list/seen";
import { start as startListList } from "../features/list/list";
import { start as startListDrag } from "../features/list/drag";
import { start as startListGathererFolders } from "../features/list/gatherer-folders";
import { start as startListModes } from "../features/list/modes";
import { start as startLayoutPanes } from "../features/layout/panes";
import { start as startLayoutNewTab } from "../features/layout/new-tab";
import { start as startAppsAppsPage } from "../features/apps/apps-page";
import { start as startNotifyNotify } from "../features/notify/notify";
import { start as startPageMainView } from "../features/page/main-view";
import { start as startChatViews } from "../features/chat/views";
import { start as startTerminalTerminal } from "../features/terminal/terminal";
import { start as startChatFilesView } from "../features/chat/files-view";
import { start as startHistoryHistory } from "../features/history/history";
import { start as startLayoutTop } from "../features/layout/top";
import { start as startChatOwnViews } from "../features/chat/own-views";
import { start as startPageStart } from "../features/page/start";
import { provideShell } from "../features/page/provide";
import { provideList } from "../features/list/provide";
import { provideLayout } from "../features/layout/provide";
import { provideChat } from "../features/chat/provide";
import { provideTerminal } from "../features/terminal/provide";
import { provideDetails } from "../features/details/provide";
import { provideTranscript } from "../features/transcript/provide";
import { provideSettings } from "../features/settings/provide";
import { provideApps } from "../features/apps/provide";
import { provideNotify } from "../features/notify/provide";
import { provideContributions } from "../features/contributions/provide";
import { start as startContributions } from "../features/contributions/contributions";
import { linkList } from "./links/list";
import { linkChat } from "./links/chat";
import { linkLayout } from "./links/layout";
import { linkViews } from "./links/views";
import { linkGroups } from "./links/groups";

/** What the page's tests, and a reader at the console, reach: its stream (e2e/streams.spec.ts), its `galaxia` and its
 * markdown (app-links, notes-links, latex). */
const agPage = Object.freeze({
  /** A stream of the dashboard's, as `new EventSource(url)`, on the page's one WebSocket (core/api/stream.ts). */
  stream,
  /** The page's `galaxia` (core/api/galaxia.ts): the calls its features make of Galaxia's interface, over its own
   * connection. */
  galaxia,
  ui: Object.freeze({ markdown }),
});
declare global {
  interface Window {
    agPage: typeof agPage;
  }
}

let started = false;

/** Each feature's part of the page's core filled: what it does for the others (core/features/) -- and the page's
 * `galaxia`, what a feature ported to the interface talks to Galaxia through (core/features/galaxia.ts). */
export function provideParts(): void {
  provide(galaxia, { ...pageGalaxia() });
  provideShell();
  provideList();
  provideLayout();
  provideChat();
  provideTerminal();
  provideDetails();
  provideTranscript();
  provideSettings();
  provideApps();
  provideNotify();
  provideContributions();
}

/** The page started, once: its features' parts filled and their links handed down, then each started in the order its
 * script ran them. */
export function startPage(): void {
  if (started) return;
  started = true;
  window.agPage = agPage;
  provideParts();
  linkList(); // the list handed the modules of the page's core and of the features it reads as they change
  linkChat(); // Chat handed what it takes of the page and the other features, and the views beside it
  linkLayout(); // the layout handed the page around it
  linkViews(); // History's host: what it asks of the page around it (and, for now, its records' place)
  linkGroups(); // Groups' host: Manage groups, what it asks of the page around it
  startLostPress(); // (first: its pointerdown, made for a press Safari lost after a drag, before anything hears the press)
  startPageData();
  startListSeen();
  startListList();
  startListDrag();
  startListGathererFolders();
  startListModes();
  startLayoutPanes();
  startLayoutNewTab();
  startAppsAppsPage();
  startNotifyNotify();
  startPageMainView();
  startPageCode();
  startChatViews();
  startTerminalTerminal();
  startChatFilesView();
  startHistoryHistory();
  startLayoutTop();
  startChatOwnViews();
  startPageStart();
  startContributions(); // (1.4: the apps' contributions followed; the top bar's status, the command palette)
  mountAgSettings();
}
