// THE PAGE'S ONE REACT ROOT (main.tsx makes it once): its providers, and every part of the page React draws.
//
// - Providers: TanStack Query's client (core/api/query.ts), for the features' queries. The store's slices
//   (core/store/: the home the stream sends, the page's own state, the theme) are zustand's: each read with its hook
//   wherever it is drawn, so they need no provider.
// - What it renders: each mount a feature opened (core/ui/mounts.tsx) -- the list, the panes' cards and frames, the
//   pop-ups, the dialogs, the settings -- through a portal into the node it draws in, while the DOM around that node is
//   still built by hand (features/page, features/layout, features/list): drawn while open, gone once closed.
// - Its effect starts the page (start.ts), once it is drawn: the hand-built features, in the order the page's script
//   ran them. A moment after the effect (a microtask), so that what each draws at once (flushSync) is drawn then, and
//   not held until React's own draw is over.
import { startPage } from "./start";
import { QueryClientProvider } from "@tanstack/react-query";
import { useLayoutEffect } from "react";
import { queryClient } from "../core/api/query";
import { Mounts } from "../core/ui/mounts";

/** The page: `start`, what starts its features (the page's own; a test's none). */
export function App({ start = startPage }: { start?: () => void }) {
  useLayoutEffect(() => {
    queueMicrotask(start);
  }, [start]);
  return (
    <QueryClientProvider client={queryClient}>
      <Mounts />
    </QueryClientProvider>
  );
}
