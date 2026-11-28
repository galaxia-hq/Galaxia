// WHAT THE LAYOUT IS HANDED of the page around it (features/layout/link.ts's LayoutPage), at the app's level, where a
// file may import any feature (application_layer/server/DESIGN.md's Rules): the page's core and shell, the shell's stream,
// the apps' actors and Settings (the app's opener), the apps' host, links and native pages, the notifications dismissed
// here -- each checked here against what the layout says it reads of them. Called once by app/start.ts, before any
// module starts.
import * as avatar from "../../core/page/avatar";
import * as helpers from "../../core/page/helpers";
import * as pageState from "../../core/page/state";
import * as appActors from "../../features/apps/app-actors";
import * as settingsApp from "../../features/apps/settings-app";
import * as appHost from "../../features/apps/host";
import * as appLinks from "../../features/apps/links";
import * as native from "../../features/apps/native";
import { snapshotPanel } from "../../features/apps/snapshot-side";
import * as notify from "../../features/notify/page";
import * as data from "../../features/page/data";
import * as mainView from "../../features/page/main-view";
import * as paneView from "../../features/page/pane-view";
import * as panel from "../../features/page/panel";
import { setLayoutPage, type LayoutPage } from "../../features/layout/link";

export function linkLayout(): void {
  setLayoutPage({
    // the page's state and panes, as the layout reads them: the panes' and the apps' panels' records are the layout's own
    // (it makes and keeps them: more than core/page/types.ts says of them), and it reads more of the home (its tasks)
    // than the page's types say
    page: pageState as unknown as LayoutPage["page"],
    helpers: { ...helpers, bareAvatar: avatar.bareAvatar, restDelay: avatar.restDelay, HUE_MAIN: avatar.HUE_MAIN },
    data,
    panel,
    mainView,
    paneView,
    appActors,
    settingsApp,
    appHost,
    // (the apps the layout hands back are those the host found: named, found, handlers)
    newPanel: (app, instance, hooks) => new appHost.AppPane(app as appHost.AppInfo, instance, hooks),
    snapshotPanel: (hooks) => snapshotPanel(hooks),
    appLinks,
    notify: { dropGone: (home) => notify.dropGone(home as Parameters<typeof notify.dropGone>[0]) },
    native,
  });
}
