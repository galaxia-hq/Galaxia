// THE PAGE'S ONE REACT ROOT (main.tsx makes it once, in a box of its own that shows nothing).
//
// - The store's slices (core/store/: the page's home, its layout, its own parts, the theme) are zustand's: each read with
//   its hook wherever it is drawn; the theme shown set on the page by its provider (Theme.tsx).
// - What it renders (Page.tsx): what changes in the page's own parts, which the build drew into index.html (Chrome.tsx)
//   -- the logo's title, its menu (Live.tsx, About.tsx) -- and each mount a feature opened (core/ui/mounts.tsx) -- the
//   top bar's counts, the list column's buttons, the menus, the computer's leave -- through a portal into the node it
//   draws in, while what the layout draws in those parts is still built by hand (features/layout): drawn while open,
//   gone once closed.
// - Its effect starts the page (start.ts), once it is drawn: the hand-built features, in the order the page's script
//   ran them. A moment after the effect (a microtask), so that what each draws at once (flushSync) is drawn then, and
//   not held until React's own draw is over.
import { startPage } from "./start";
import { useLayoutEffect } from "react";
import { Page } from "./Page";

/** The page: `start`, what starts its features (the page's own; a test's none). */
export function App({ start = startPage }: { start?: () => void }) {
  useLayoutEffect(() => {
    queueMicrotask(start);
  }, [start]);
  return <Page />;
}
