// The page's stores (zustand): its own state -- the home it follows, each handed to it as a copy of its own by
// `HomeCopies` (./home.ts), the page's own pane's actor, paused, the follow (./page.ts) -- and its theme (./theme.ts).
import { replyBlocksFrom } from "@galaxia/ui/md";
import { usePage } from "./page";

export { HomeCopies } from "./home";
export { usePage } from "./page";

// The harnesses' reply blocks a message's Markdown draws as cards (@galaxia/ui's md.ts): the home's harness_info.
replyBlocksFrom(() => usePage.getState().home?.harness_info || {});
