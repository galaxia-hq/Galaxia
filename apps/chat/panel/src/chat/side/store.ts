// How a turn's files are shown in the Chat view: the reader's choices, kept in this browser -- the kinds of file
// switched off in the files' legend, the files in temporary folders and those only git changed shown, the background
// tasks' and the artifacts' sections under the conversation opened -- and, for each actor shown, whether its pane is too narrow for a file
// picked to show beside the conversation (there it opens over it; this page's alone). A change draws that again;
// nothing else of the page.
import { create } from "zustand";
import * as prefs from "../../core/prefs";

const KINDS_KEY = "ag-platform-files-hidden-kinds",
  TMP_KEY = "ag-platform-files-tmp",
  GIT_KEY = "ag-platform-files-git",
  BG_KEY = "ag-platform-files-bg-open",
  LEFT_KEY = "ag-platform-files-left-open",
  ART_KEY = "ag-platform-chat-artifacts-open";

/** A pane under this many pixels (two side by side, a small window) has no room for a file beside the conversation:
 * there a file picked opens over the conversation (files-view.css), until closed or the pane widens. */
export const NARROW_SIDE = 760;

export interface SideState {
  /** the kinds of file left out of the files shown, their legend's switches: search hits, until switched on */
  hiddenKinds: ReadonlySet<string>;
  showTmp: boolean;
  showGit: boolean;
  /** the background tasks' section opened; the one of those left running (a server); the artifacts' */
  bgOpen: boolean;
  leftOpen: boolean;
  artOpen: boolean;
  /** each actor's pane too narrow for a file beside the conversation, by its key */
  narrow: Readonly<Record<string, boolean>>;
  switchKind: (kind: string) => void;
  setTmp: (on: boolean) => void;
  setGit: (on: boolean) => void;
  openBackground: (open: boolean) => void;
  openLeft: (open: boolean) => void;
  openArtifacts: (open: boolean) => void;
  /** actor `key`'s pane's width now, as against NARROW_SIDE */
  setNarrow: (key: string, narrow: boolean) => void;
}

/** The files' look as actor `key`'s Chat draws them: the choices, and whether its pane is narrow. */
export type SideOf = Omit<SideState, "narrow"> & { narrow: boolean };

export const useSide = create<SideState>()((set, get) => ({
  hiddenKinds: new Set((prefs.list(KINDS_KEY) as string[] | null) || ["hit"]),
  showTmp: prefs.flag(TMP_KEY),
  showGit: prefs.flag(GIT_KEY),
  bgOpen: prefs.flag(BG_KEY),
  leftOpen: prefs.flag(LEFT_KEY),
  artOpen: prefs.flag(ART_KEY),
  narrow: {},
  switchKind: (kind) => {
    const hiddenKinds = new Set(get().hiddenKinds);
    if (hiddenKinds.has(kind)) hiddenKinds.delete(kind);
    else hiddenKinds.add(kind);
    prefs.keep(KINDS_KEY, [...hiddenKinds]);
    set({ hiddenKinds });
  },
  setTmp: (showTmp) => {
    prefs.setFlag(TMP_KEY, showTmp);
    set({ showTmp });
  },
  setGit: (showGit) => {
    prefs.setFlag(GIT_KEY, showGit);
    set({ showGit });
  },
  openBackground: (bgOpen) => {
    prefs.setFlag(BG_KEY, bgOpen);
    set({ bgOpen });
  },
  openLeft: (leftOpen) => {
    prefs.setFlag(LEFT_KEY, leftOpen);
    set({ leftOpen });
  },
  openArtifacts: (artOpen) => {
    prefs.setFlag(ART_KEY, artOpen);
    set({ artOpen });
  },
  setNarrow: (key, narrow) => {
    if (get().narrow[key] !== narrow) set({ narrow: { ...get().narrow, [key]: narrow } });
  },
}));

/** The files' look as actor `key`'s Chat draws them. */
export const sideOf = (s: SideState, key: string): SideOf => ({ ...s, narrow: !!s.narrow[key] });
/** The same, drawn again as it changes. */
export const useSideOf = (key: string): SideOf => sideOf(useSide(), key);
