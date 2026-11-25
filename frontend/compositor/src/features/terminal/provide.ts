// What the terminals do for the page's shell (core/features/terminal.ts): filled as the page starts (app/start.ts),
// before any feature starts.
import { provide, terminal } from "../../core/features";
import { shellCard } from "./shell";
import { termsKept } from "./term";

export function provideTerminal(): void {
  provide(terminal, { termsKept, shellCard: (p, id) => shellCard(p, id) });
}
