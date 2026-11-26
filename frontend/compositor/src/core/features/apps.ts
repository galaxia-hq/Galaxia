// The apps (features/apps/): what the other features ask of their host -- the apps installed, read; one by its name.

export interface Apps {
  load(gatherer?: string): Promise<unknown>;
  /** whether the apps have been read once (Chat's among them: what draws the agents' panes) */
  readYet(): boolean;
  named(name: string): { label?: string } | undefined;
  /** (1.4) the app drawing a place of the screen's own (its `[panel] slot`: "corner", ...), if one is found */
  inSlot(slot: string): { name: string } | null;
}

export const apps = {} as Apps;
