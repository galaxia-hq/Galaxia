// What Details does for the page's shell (core/features/details.ts): filled as the page starts (app/start.ts), before
// any feature starts.
import { details, provide } from "../../core/features";
import { agentOf, followAgents } from "./agent";
import { useEvents } from "./events";
import { counted } from "./model";
import { detailsShown, drawDetails } from "./mount";
import { loadContext, pickedFor, shownRead, usePicked } from "./store";

type Feed = Parameters<typeof drawDetails>[0];
type Agent = Parameters<typeof shownRead>[0];

export function provideDetails(): void {
  provide(details, {
    counted: (reads) => counted(reads as Parameters<typeof counted>[0]),
    detailsShown,
    shownRead: (agent, actor) => shownRead(agent as Agent, pickedFor(usePicked.getState(), actor)),
    loadContext,
    drawDetails: (feed, host) => drawDetails(feed as unknown as Feed, host),
    events: () => useEvents.getState().feed,
    followAgents,
    agentOf,
  });
}
