// READER (DESIGN.md, step 15, section 2): what the reader chose -- actors saved for later (saved.ts), looked at
// (seen.ts), groups hidden or kept in view (hiding.ts), each actor's avatar (avatars.ts) -- the only part that writes
// galaxia.db's `saved`, `seen`, `hiding` and `avatars`; and saved actors' processes put away when left unused
// (rest.ts). Its answers (the Python server's apps/organize.py's save and hide, apps/home.py's `looked`, api/home.py's
// /api/saved and /api/seen, application_side.py's saved, save, unsave):
//
//     agents.save {group, channel, saved}     POST /api/saved {gatherer, channel, saved}: saved for later, or no
//                                             longer -> every one saved; every open page's list rung
//     home.seen {seen}                        POST /api/seen {seen: [[gatherer, channel, last], ...]}: those actors
//                                             looked at -> every one seen. Not rung: the page that looked has it, the
//                                             others with their next home
//     groups.hide {group, choice}             "hidden" / "shown" / "" kept for the group -> every choice; rung
//     application.saved, save, unsave         the agent layer's asking (`galaxia actors save`): a group's saved
//                                             marks; one saved, one no longer
//
// A caller's mistake (ReaderError: a ValueError's) is a route's 400 {error}, a call's "invalid".
import fs from "node:fs";
import type { Calls, CallContext } from "../protocols/dispatch.ts";
import { AppError } from "../protocols/dispatch.ts";
import type { Routes, Req } from "../protocols/http.ts";
import type { AgentCalls, Callbacks } from "../protocols/services.ts";
import type { Reader as Offered, SavedMarks } from "../protocols/reader.ts";
import type { Changes } from "../shared/changes.ts";
import { answer, HttpError, jsonBody } from "../shared/http_answers.ts";
import { str, truthy } from "../shared/habits.ts";
import type { Store } from "../shared/store.ts";
import { Avatars } from "./avatars.ts";
import { ReaderError } from "./errors.ts";
import { Hiding } from "./hiding.ts";
import { Rest } from "./rest.ts";
import { Saved } from "./saved.ts";
import { Seen } from "./seen.ts";

export const PART = "reader";

export class Reader implements Offered {
  readonly savedMarks: Saved;
  readonly seenMarks: Seen;
  readonly hidden: Hiding;
  readonly pictures: Avatars;
  readonly rest: Rest;
  private changes: Changes;

  constructor(o: { store: Store; changes: Changes; avatars: string; agents: AgentCalls; now: () => number }) {
    this.changes = o.changes;
    this.savedMarks = new Saved(o.store);
    this.seenMarks = new Seen(o.store);
    this.pictures = new Avatars(o.store, o.avatars);
    this.hidden = new Hiding(o.store);
    this.rest = new Rest(o.agents, () => this.saved(), o.now);
  }

  // -- what it offers the other parts

  saved(): SavedMarks {
    return this.savedMarks.stored();
  }

  choose(group: string, channel: string, save: boolean): SavedMarks {
    return this.savedMarks.choose(group, channel, save);
  }

  seen(): Record<string, Record<string, number>> | null {
    return this.seenMarks.stored();
  }

  hiding(): Record<string, string> {
    return this.hidden.stored();
  }

  avatars<H extends { gatherers: { name: string; agents: Record<string, unknown>[] }[] }>(home: H): H {
    return this.pictures.assign(home);
  }

  /** views/home.py's `snapshot`'s: each actor's picture as kept (avatars.py's `attach` on `kept()`), none given, and
   * the text of each picture an actor has. */
  avatarsKept<H extends { gatherers: { name: string; agents: Record<string, unknown>[] }[] }>(
    home: H,
  ): [H, Record<string, string>] {
    const [has, said] = this.pictures.kept();
    const listed = this.pictures.attach(home, has, this.pictures.pictures(), said);
    const texts: Record<string, string> = {};
    for (const g of listed.gatherers)
      for (const a of g.agents) {
        const name = a.avatar;
        if (typeof name !== "string" || !name || name in texts) continue;
        const file = this.pictures.path(name);
        if (file) texts[name] = fs.readFileSync(file, "utf8");
      }
    return [listed, texts];
  }

  // -- its answers

  private ring(): void {
    this.changes.ring(null, "list"); // every open page's list
  }

  /** {gatherer, channel, saved}: the actor saved for later, or no longer -> every one saved (organize.py's `save`). */
  save(body: Record<string, unknown>): SavedMarks {
    const kept = this.savedMarks.choose(str(body.gatherer), str(body.channel), truthy(body.saved));
    this.ring();
    return kept;
  }

  /** {gatherer, choice}: keep "hidden" / "shown" / "" for it -> every choice (organize.py's `hide`). */
  hide(body: Record<string, unknown>): Record<string, string> {
    const kept = this.hidden.choose(str(body.gatherer), str(body.choice));
    this.ring();
    return kept;
  }

  /** The calls it answers, registered with the gate; its routes, with front/; its calls back, with link/. */
  register(gate: Calls, routes: Routes, callbacks: Callbacks): void {
    gate.answer(PART, {
      "agents.save": call((a) => this.save(renamed(a, { group: "gatherer" }))),
      "groups.hide": call((a) => this.hide(renamed(a, { group: "gatherer" }))),
      "home.seen": call((a) => this.seenMarks.look(a.seen)),
    });
    routes.add(
      "POST",
      "/api/saved",
      route((body) => this.save(body)),
      PART,
    );
    routes.add(
      "POST",
      "/api/seen",
      route((body) => this.seenMarks.look(body.seen)),
      PART,
    );
    callbacks.answer("application", {
      saved: (a) => this.saved()[String(a.group)] ?? {},
      save: (a) => {
        this.savedMarks.choose(String(a.group), String(a.agent), true);
        return null;
      },
      unsave: (a) => {
        this.savedMarks.choose(String(a.group), String(a.agent), false);
        return null;
      },
    });
  }
}

/** A call's arguments as its route's body: each given, under the route's name where it has another (organize.py's
 * `_set`). */
export function renamed(a: Record<string, unknown>, names: Record<string, string>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(a)) if (v !== null && v !== undefined) out[names[k] ?? k] = v;
  return out;
}

/** A call of the system tier: its argument's mistakes (a ValueError's, as a route answers 400) invalid. */
function call(fn: (a: Record<string, unknown>) => unknown) {
  return (_c: CallContext, a: Record<string, unknown>) => {
    try {
      return fn(a);
    } catch (err) {
      if (err instanceof ReaderError) throw new AppError(err.message, 400);
      throw err;
    }
  };
}

/** A route of the platform's own origin: its body a JSON object, its answer JSON; a caller's mistake 400 {error}. */
function route(fn: (body: Record<string, unknown>) => unknown) {
  return (req: Req) => {
    const body = jsonBody(req.body);
    try {
      return answer(fn(body));
    } catch (err) {
      if (err instanceof ReaderError) throw new HttpError(400, err.message);
      throw err;
    }
  };
}
