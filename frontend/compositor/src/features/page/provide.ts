// What the page's shell does for the other features (core/features/shell.ts): filled as the page starts
// (app/start.ts), before any feature starts.
import { provide, shell } from "../../core/features";
import { render, refresh, setLive } from "./data";
import { look, setAbout } from "./look";
import { allPanes, paneInfo, paneKey, paneWith } from "./pane-view";
import { keepingPlace } from "./place";
import { connect, streamTake } from "./stream";

export function provideShell(): void {
  provide(shell, {
    setAbout,
    look: (a) => look(a),
    connect: () => connect(),
    streamTake: (name, data, mine) => streamTake(name, data, mine),
    keepingPlace,
    setLive,
    render: (now) => render(now),
    refresh: (now) => refresh(now),
    allPanes,
    paneKey,
    paneInfo,
    paneWith,
  });
}
