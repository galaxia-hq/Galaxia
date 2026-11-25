// The terminals (features/terminal/): what the page's shell asks of them.
import type { Pane } from "../page/types";

export interface Terminal {
  /** the terminals of the sessions no pane shows let go of */
  termsKept(sids: Iterable<string>): void;
  /** a shell's pane: its card, its terminal in it */
  shellCard(p: Pane, id: string): Node;
}

export const terminal = {} as Terminal;
