// The harnesses as Chat reads them: their facts as its stream sent them (data.ts: agents.view's {harnesses}), or the
// page's (a snapshot's, or before any stream sent them) -- a harness's name for a person, whether an actor can be
// messaged here (a harness the dashboard runs, a directory to resume it in), the harnesses the dashboard runs.
import type { Home } from "../../core/api/types";
import { canChat, harnessLabel, runnableNames as runnableIn } from "../../core/model/harness";
import { harnessesOf } from "./data";
import { P } from "./link";
import type { Actor, Harnesses } from "./types";

/** The harnesses' facts now. */
export const harnessFacts = (): Harnesses | null => harnessesOf(P().pageHarnesses());

// (core/model/harness.ts reads a home's harness_info and harness_default: all the facts are)
const asHome = () => harnessFacts() as Home | null;

/** Harness `h`'s name for a person. */
export const harnessName = (h: string | null | undefined): string => harnessLabel(asHome(), h);

/** Whether actor `a` can be messaged here. */
export const hasChat = (a: Actor | null | undefined): boolean => canChat(asHome(), a);

/** The harnesses the dashboard runs, by their names for a person (`join`: "and", "or"). */
export const runnableNames = (join: string): string => runnableIn(asHome(), join);
