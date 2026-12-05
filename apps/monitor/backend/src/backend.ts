// The Monitor's backend (DESIGN.md, step 15, section 3: the Monitor's cards out of the platform, whose home.monitor
// made them until then): each actor's card, of its latest turn (cards.ts), read through the system tier as Chat's
// backend reads an agent's view -- agents.events, agents.event_body, agents.watch_events, agents.now: the capability
// `chat` -- by @galaxia/turns' Chats, which keeps what it read in the Monitor's own data folder,
// <home>/apps/monitor/data/chats/, and follows it from its cursor. `setup(galaxia)` registers what it answers on the
// `galaxia` object (connect()'s, in main.ts, or a test's FakeGalaxia's): its panel's requests, needing no instance:
//
//   POST   cards   {actors: [[group, channel, cwd?], ...]}   each one's card, 120 at most, in their order:
//                  -> {actors: [{gatherer, channel, turns, at, asked, more, said, now, work, steps, calls, files}]} --
//                  {turns: 0} before its first message, {error} where it could not be read
//
// A refusal is the SDK's: 400 {"error": "invalid", message} where `actors` is not so.
import type { Galaxia } from "@galaxia/app";
import { system } from "@galaxia/app/system";
import { Chats, type ChatsOptions } from "@galaxia/turns/keep";
import { cards, wanted } from "./cards.ts";

/** What a test changes: how long an agent's turns are followed unasked, how soon what is kept is written
 * (@galaxia/turns/keep); `warm`: the views kept read back as it starts (default: yes). */
export type MonitorOptions = { chats?: ChatsOptions; warm?: boolean };

/** The agents' turns kept by the backend set up last (a test's, to close). */
export let kept: Chats | null = null;

export function setup(galaxia: Galaxia, o: MonitorOptions = {}): void {
  const folder = galaxia.data.folder();
  folder.catch(() => {}); // (asked again by each read of it)
  // (its cards are of the latest turn alone: an agent's earlier turns never read whole unasked)
  const turns = (kept = new Chats(system.of(galaxia).agents, folder, { earlier: "asked", ...o.chats }));
  if (o.warm !== false) void turns.warm(); // the cards' turns kept read back as it starts with the platform
  galaxia.requests.post("cards", async (_here, body: { actors?: unknown }) => ({
    actors: await cards(turns, wanted(body?.actors)),
  }));
}
