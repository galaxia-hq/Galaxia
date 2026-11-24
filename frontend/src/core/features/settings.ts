// ag's settings (features/settings/): what the page's shell asks of them -- its config.toml's dialog, and the panel's
// loading.

export interface Settings {
  fileOpen(): boolean;
  closeFile(): void;
  load(): Promise<unknown>;
}

export const settings = {} as Settings;
