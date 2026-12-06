// A conversation's event as the passes read it (heads.ts's Ev; agent.ts's reads): its parts, what a preview cut of them
// that the view reads whole read whole, the sizes of the strings cut, and the rows of others' events and the calls that
// run tests the view keeps. Apart from agent.ts, which keeps an agent's events and view.
import { AGENTS_OWN } from "./esc.ts";
import type { Ev } from "./heads.ts";
import { valueAt } from "./kinds.ts";
import { Kind, type Event, type Obj, type Part, type Source } from "./types.ts";
import { doings, TESTS_FAILED } from "./work.ts";

/** A conversation's event as the passes read it (module doc of heads.ts's Ev): what a preview cut of it that the view
 * reads whole read whole -- a subagent's report, another session's message (their words), a test run's output (what
 * failed), a call's input or view a list of which was cut (shown clipped, as a whole) -- and the sizes of the strings
 * cut (`_call_view`'s clip). The files a harness's note gives the agent left out: a turn's files', not the view's. */
export async function lean(e: Event, source: Source, seen: { others: number[]; tests: Set<string> }): Promise<Ev> {
  const parts = e.parts.map((p) => ({ ...p }));
  await doings(e, parts, source);
  const p = e.properties || {};
  const ev: Ev = {
    row: e.row,
    type: e.type,
    at: e.at,
    parts,
    stored: p.kind && p.words !== null && p.words !== undefined ? [p.kind as string, p.words as string] : null,
  };
  if (!AGENTS_OWN.has(e.type) && e.type !== "user_message") seen.others.push(e.row);
  if (p.kind === Kind.SKILL && p.call_id) for (const x of parts) if (x.kind === "note") x.loaded_by = String(p.call_id);
  const cutAt = new Map<number, Event["cut"]>();
  for (const c of e.cut || [])
    if (c.path[0] === "parts" && typeof c.path[1] === "number") {
      if (!cutAt.has(c.path[1])) cutAt.set(c.path[1], []);
      cutAt.get(c.path[1])!.push(c);
    }
  for (let i = 0; i < parts.length; i++) {
    const x = parts[i];
    const cuts = cutAt.get(i) || [];
    if (x.kind === "call") {
      if (x.id && x.doing === "test") seen.tests.add(x.id);
      for (const key of ["input", "view"] as const) {
        const mine = cuts.filter((c) => c.path[2] === key);
        if (mine.some((c) => Array.isArray(valueAt(x, c.path.slice(2) as (string | number)[])))) {
          (x as unknown as Obj)[key] = await source.body(e.row, ["parts", i, key]); // (a list cut: whole)
          continue;
        }
        for (const c of mine) (ev.cuts ||= {})[`${i}/${c.path.slice(2).join("/")}`] = c.size;
      }
    } else if (x.kind === "result") {
      if (x.id && seen.tests.has(x.id)) {
        let text = x.text || "";
        if (cuts.some((c) => c.path[2] === "text") && !TESTS_FAILED.test(text))
          text = String((await source.body(e.row, ["parts", i, "text"])) ?? "");
        if (TESTS_FAILED.test(text)) (ev.failed ||= {})[i] = true;
      }
    } else if (x.kind === "note" && x.said) {
      const kind = x.said.kind;
      if ((kind === Kind.AGENT_REPORT || kind === Kind.PEER_MESSAGE) && cuts.some((c) => c.path[2] === "said"))
        x.said = (await source.body(e.row, ["parts", i, "said"])) as Part["said"];
      if (x.said?.detail && "loaded" in x.said.detail) {
        const rest = { ...x.said.detail };
        delete rest.loaded;
        x.said = { ...x.said, detail: rest };
      }
    }
  }
  return ev;
}
