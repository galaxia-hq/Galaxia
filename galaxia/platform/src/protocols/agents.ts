// What agents/ asks of the other parts (DESIGN.md, step 15, section 2: agents/ answers what apps ask of agents -- an
// agent's pane (the `chat` capability: views, sends, Esc, answers, terminals, uploads, history), starts (an actor, a
// coordinator), settings (`config`), models), handed in by main.ts. It writes no table: an agent is the agent layer's
// (AgentAPI), the home it lists agents from overview/'s, where instances are and who is attached relationships/', an
// app's own messages and agents apps/'. What it keeps is the files pasted into a message (`<home>/uploads`).
import type { Instance } from "./apps.ts";
import type { Bound } from "./dispatch.ts";
import type { HomeView } from "./overview.ts";
import type { AgentCalls } from "./services.ts";
import type { SavedMarks } from "./relationships.ts";

type Row = Record<string, unknown>;

/** What apps/ does for agents/ (the Python server's AppHost's `send_agent`, `start_agent`, and app_agents.py's
 * Messenger), each refusal an AppError of its status: apps/' Host is one. */
export interface AppsForAgents {
  /** a message of app `app`'s to agent `channel` attached to `instance`, as the user (`message_agents`) */
  sendAgent(app: string, instance: Instance, channel: unknown, text: unknown): Promise<void>;
  /** a new agent of app `app`'s own, attached to `instance`, started with `text` (`o`: name, harness, model, folder)
   * -> its channel */
  startAgent(app: string, instance: Instance, text: unknown, o: Row): Promise<string>;
  messenger: {
    /** the message to any agent of group `group`, in its harness's own screen, from `sender` (an app): one not
     * started here taken in first */
    send(group: string, channel: string, text: string, sender: string | null): Promise<void>;
  };
}

export interface AgentsParts {
  /** the agent service */
  agents: AgentCalls;
  /** overview/: the home as the page gets it (an agent as the home lists it), and the hub a pane's stream waits on */
  home: Pick<HomeView, "read" | "watch" | "drop" | "timing">;
  /** relationships/: the coordinator agent over `node`, started if it has none -> its session (folders/coordinators.py)
   * */
  coordinator(node: string, cwd: string | null, harness: string | null): Promise<Row>;
  /** relationships/: the channels of the agents attached to an instance */
  attached(instance: Bound): string[];
  /** relationships/: the instance a call is bound to, whole (its name, title and data) */
  instance(bound: Bound): Instance;
  /** apps/: an app's messages to agents, and agents of its own started */
  apps: AppsForAgents;
  /** where a file pasted into a message is kept (<home>/uploads) */
  uploads: string;
  /** the one "now", seconds */
  now(): number;
  /** a line on stderr */
  say(line: string): void;
  /** every actor saved for later (relationships/' marks): put_away.ts leaves the others alone */
  saved(): SavedMarks;
  /** relationships/: a new agent's Local executor, where the platform setting gives every agent one -- opened at its
   * folder (serving.ts's `openLocal`) */
  localExecutor?(session: Row): Promise<unknown>;
}

/** Each actor's avatar (agents/avatars.ts), as the overview gives every actor of the home one. */
export interface AvatarsOffered {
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
