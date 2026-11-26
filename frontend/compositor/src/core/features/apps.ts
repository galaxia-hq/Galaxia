// The apps (features/apps/): what the other features ask of their host -- the apps installed, read; one by its name.

export interface Apps {
  load(gatherer?: string): Promise<unknown>;
  /** whether the apps have been read once (Chat's among them: what draws the agents' panes) */
  readYet(): boolean;
  named(name: string): { label?: string } | undefined;
}

export const apps = {} as Apps;
