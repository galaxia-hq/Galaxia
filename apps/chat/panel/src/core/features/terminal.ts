// The terminals (features/terminal/): what the page's shell asks of them.

export interface Terminal {
  /** the terminals of the sessions no pane shows let go of */
  termsKept(sids: Iterable<string>): void;
}

export const terminal = {} as Terminal;
