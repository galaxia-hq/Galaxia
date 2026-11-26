// The apps (features/apps/): what the other features ask of their host -- the apps installed, read; one by its name.

export interface Apps {
  load(gatherer?: string): Promise<unknown>;
  named(name: string): { label?: string } | undefined;
  /** (1.4) the app drawing a place of the screen's own (its `[panel] slot`: "corner", ...), if one is found */
  inSlot(slot: string): { name: string } | null;
}

export const apps = {} as Apps;
