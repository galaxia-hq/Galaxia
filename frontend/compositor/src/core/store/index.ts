// The page's state that more than one view reads: what the server streams. For now the old page's stream feeds it
// (src/features/layout/seen.ts's takeHome, each home made from the stream's patches by `SyncedHome`: ./home.ts); the
// stream moves here with the shell (application_layer/server/DESIGN.md, A6).
import { replyBlocksFrom } from "@galaxia/ui/md";
import { create } from "zustand";
import type { Home } from "../api/types";

export { SyncedHome } from "./home";

export interface PlatformState {
  home: Home | null;
  setHome: (home: Home | null) => void;
}

export const usePlatform = create<PlatformState>()((set) => ({
  home: null,
  setHome: (home) => set({ home }),
}));

// The harnesses' reply blocks a message's Markdown draws as cards (@galaxia/ui's md.ts): the home's harness_info.
replyBlocksFrom(() => usePlatform.getState().home?.harness_info || {});
