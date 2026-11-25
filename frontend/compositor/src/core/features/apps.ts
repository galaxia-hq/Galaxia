// The apps (features/apps/): what the other features ask of their host -- the apps installed, read; one by its name.

export interface Apps {
  load(gatherer?: string): Promise<unknown>;
  named(name: string): { label?: string } | undefined;
}

export const apps = {} as Apps;
