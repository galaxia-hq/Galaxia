// What the page's shell does for the other features (core/features/shell.ts): filled as the page starts
// (app/start.ts), before any feature starts.
import { provide, shell } from "../../core/features";
import { setLive } from "./data";
import { look, setAbout } from "./look";

export function provideShell(): void {
  provide(shell, {
    setAbout,
    look: (a) => look(a),
    setLive,
  });
}
