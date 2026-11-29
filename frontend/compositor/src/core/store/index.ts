// The page's stores (zustand): its own state -- the home the stream sends, each made from its patches by `SyncedHome`
// (./home.ts), the page's own pane's actor, paused, the stream (./page.ts) -- and its theme (./theme.ts).
import { replyBlocksFrom } from "@galaxia/ui/md";
import { usePage } from "./page";

export { SyncedHome } from "./home";
export { usePage } from "./page";

// The harnesses' reply blocks a message's Markdown draws as cards (@galaxia/ui's md.ts): the home's harness_info.
replyBlocksFrom(() => usePage.getState().home?.harness_info || {});
