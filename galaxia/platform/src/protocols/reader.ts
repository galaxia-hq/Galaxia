// What reader/ offers the other parts (DESIGN.md, step 15, section 2: `Reader`): what the reader keeps of groups and
// agents -- each actor saved, looked at (seen), each group hidden or shown, each actor's avatar -- read as the home
// folds them in (home/, step 15.4), and saved marks as places/ files and closes actors.

/** {group: {channel: when saved}} */
export type SavedMarks = Record<string, Record<string, string>>;

export interface Reader {
  /** every actor saved, {group: {channel: when}}: {} when none is kept */
  saved(): SavedMarks;
  /** the actor saved for later (`save`) or no longer -> every one saved after */
  choose(group: string, channel: string, save: boolean): SavedMarks;
  /** {group: {channel: its last when looked at}}: null when none was ever kept */
  seen(): Record<string, Record<string, number>> | null;
  /** {group: "hidden" | "shown"} */
  hiding(): Record<string, string>;
  /** each actor of a home (the agent layer's, AgentAPI's `home_agents` shape: {gatherers: [{name, agents}]}) with no
   * picture given one, kept, and every actor's `avatar`, `avatar_hue`, `avatar_motion`, `avatar_hello` set (in place)
   * -> the home */
  avatars<H extends { gatherers: { name: string; agents: Record<string, unknown>[] }[] }>(home: H): H;
  /** The same, every actor's picture as kept and none given: nothing written (a page written with its data inside it,
   * `galaxia --out`) -> the home, and each picture its actors have, {"<kind>/<name>": its SVG's text} */
  avatarsKept<H extends { gatherers: { name: string; agents: Record<string, unknown>[] }[] }>(
    home: H,
  ): [H, Record<string, string>];
}
