// What the page looks up in its home: a gatherer by its name.
import { state } from "./state";
import type { PageGatherer } from "./types";

/** The gatherer of the home now named `name`; null for none (core/model/keys.ts keys its items by its name). */
export const gathererNamed = (name: string | null | undefined): PageGatherer | null =>
  (state.home && state.home.gatherers.find((x) => x.name === name)) || null;
