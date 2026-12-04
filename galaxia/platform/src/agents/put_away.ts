// A saved actor's process PUT AWAY once it has been left unused for REST_SECONDS (application_layer/server/saved.py's
// `resting` and Rest): the platform's own process for it -- its terminal, or its message box's agent -- ended as a
// restart ends it, kept (AgentAPI's `put_away`), so it shows Idle and its next message or terminal resumes it. Unused
// (`resting`): its turn over, with nothing of it running in the background or waiting on the user; no activity of it
// (a call, an event: its record's `last`), nothing typed into its terminal, no process started for it, for
// REST_SECONDS; and no page has it open in a pane (`shown`). Its status is read for it alone (AgentAPI's
// `home_records`), not the whole home. A process the platform does not run (a terminal outside it) is never touched.
// (DESIGN.md, step 15, section 3: a candidate for the agent layer's runtime later, not in this step.)
import type { AgentCalls } from "../interfaces/services.ts";
import type { SavedMarks } from "../interfaces/relationships.ts";

export const REST_SECONDS = 120; // how long a saved actor's process is left unused before it is put away
export const REST_CHECK = 10; // how often that is looked at
const IDLE = "idle"; // the agent layer's StatusCode.IDLE

type Row = Record<string, unknown>;

/** The sessions whose process to put away (module doc), of a home's `home` ({saved, gatherers: [{name, agents}]}):
 * `shown`, the channels a page has open. */
export function resting(
  home: { saved: SavedMarks; gatherers: { name: string; agents: Row[] }[] },
  shown: ReadonlySet<string>,
  now: number,
): string[] {
  const saved = home.saved || {};
  const out: string[] = [];
  for (const g of home.gatherers || []) {
    const mine = saved[g.name] || {};
    for (const a of g.agents) {
      const s = (a.session || {}) as Row;
      const channel = String(a.channel);
      if (!s.pid || !(channel in mine || (typeof s.started_as === "string" && s.started_as in mine))) continue;
      const queued = Array.isArray(s.queued) ? s.queued.length > 0 : !!s.queued;
      if (a.status !== IDLE || s.status === "starting" || s.status === "running" || queued || shown.has(channel))
        continue;
      const used = Math.max(Number(a.last || 0), Number(s.typed || 0), Number(s.since || 0));
      if (now - used >= REST_SECONDS) out.push(String(s.session_id));
    }
  }
  return out;
}

/** Every REST_CHECK seconds, the saved actors' processes left unused put away (module doc): `agents`, the agent
 * service's calls; `shown`, the actors the pages have open ({group, channel}: overview/'s, from 15.4; none known,
 * none); `saved`, reader's marks. Of the gatherers, only the actors that may be due are read: saved, with a process of
 * the
 * platform's, not shown, not started or typed into for REST_SECONDS. */
export class Rest {
  private timer: NodeJS.Timeout | null = null;
  private looking = false;

  private agents: AgentCalls;

  private saved: () => SavedMarks;
  private now: () => number;
  shown: () => Iterable<[string, string]>;

  constructor(
    agents: AgentCalls,
    saved: () => SavedMarks,
    now: () => number,
    shown: () => Iterable<[string, string]> = () => [],
  ) {
    this.agents = agents;
    this.saved = saved;
    this.now = now;
    this.shown = shown;
  }

  start(): void {
    if (this.timer) return;
    this.timer = setInterval(() => {
      if (this.looking) return;
      this.looking = true;
      this.check()
        .catch(() => undefined) // never stop looking
        .finally(() => {
          this.looking = false;
        });
    }, REST_CHECK * 1000);
    this.timer.unref();
  }

  /** The sessions put away now. */
  async check(at?: number): Promise<string[]> {
    const now = at ?? this.now();
    const kept = this.saved();
    const names = new Set(Object.values(kept).flatMap((g) => Object.keys(g)));
    if (!names.size) return [];
    const shown = new Set([...this.shown()].map(([, c]) => c));
    const started = (await this.agents.call("sessions")) as Row[];
    const maybe = new Map<string, Set<string>>(); // gatherer -> its sessions that may be due
    for (const s of started) {
      const sid = String(s.session_id);
      if (
        s.pid &&
        (names.has(sid) || (typeof s.started_as === "string" && names.has(s.started_as))) &&
        !shown.has(sid) &&
        now - Math.max(Number(s.since || 0), Number(s.typed || 0)) >= REST_SECONDS
      ) {
        const g = String(s.gatherer);
        if (!maybe.has(g)) maybe.set(g, new Set());
        (maybe.get(g) as Set<string>).add(sid);
      }
    }
    const gatherers: { name: string; agents: Row[] }[] = [];
    for (const [g, sids] of maybe) {
      try {
        const agents = (await this.agents.call("home_records", { group: g, agents: [...sids].sort() })) as Row[];
        gatherers.push({ name: g, agents });
      } catch {
        continue; // not read: left as it is, till the next look
      }
    }
    const out: string[] = [];
    for (const sid of resting({ saved: kept, gatherers }, shown, now))
      if (await this.agents.call("put_away", { agent: sid, unused_since: now - REST_SECONDS })) out.push(sid);
    return out;
  }

  close(): void {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
  }
}
