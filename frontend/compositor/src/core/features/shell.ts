// The page's shell (features/page/): what the other features ask of it -- the settings panel, the page's look, its
// live state said.

export interface Shell {
  /** the logo's menu opened or closed (look.ts) */
  setAbout(open: boolean): void;
  /** the page's look as Settings picks it -- `theme`, `avatars`, each given set and kept in this browser -- -> both as
   * they are now (look.ts: the system tier's config.look, the page's to answer) */
  look(args: { theme?: unknown; avatars?: unknown }): { theme: string; avatars: string };
  /** the page's live state said (data.ts) */
  setLive(text: string): void;
}

export const shell = {} as Shell;
