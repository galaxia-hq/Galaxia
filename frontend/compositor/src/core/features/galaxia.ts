// The page's `galaxia` (core/api/galaxia.ts): the interface a feature ported to it talks to Galaxia through -- the
// system tier's calls and the public ones that need no instance, as a first party panel has them -- in place of the
// page's own routes (core/api/client.ts, stream.ts), so that moving the feature into a frame is a change of transport,
// not a rewrite (DESIGN.md, "The end", step 3). Filled as the page starts (app/start.ts), before any feature starts; a
// test fills it with a fake's (core/api/testing.ts's `fakeGalaxia`: @galaxia/kit/testing's FakeGalaxia).
import type { PageGalaxia } from "../api/galaxia";

export type { PageGalaxia };

export const galaxia = {} as PageGalaxia;
