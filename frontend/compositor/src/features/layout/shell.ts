// What the page's shell does for the other features: the logo's menu opened or closed (look.ts), the page's look as
// Settings picks it -- `theme`, `avatars`, each given set and kept in this browser -- -> both as they are now (the
// system tier's config.look, the page's to answer), its live state said (data.ts).
import { setLive } from "./page-data";
import { look, setAbout } from "./page-look";

export const shell = {
  setAbout,
  look: (a: { theme?: unknown; avatars?: unknown }) => look(a),
  setLive,
};
