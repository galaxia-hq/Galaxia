// Chat's backend (DESIGN.md "Apps: plan" G.2): what only Chat keeps, moved into it from the server -- the History view's
// records (records.ts; extracts.py's), the reader's own chat views (views.ts; galaxia_home.py's) and, step 11b, Chat's
// view of each agent it shows (view/: made from the agent's events, kept from a cursor) -- kept in Chat's own data
// folder, <home>/apps/chat/data/ (records/, views/, chats/). `setup(galaxia)` registers what it answers on the
// `galaxia` object (connect()'s, in main.ts, or a test's FakeGalaxia's): its panel's requests, each a route, none
// needing an instance (`galaxia.request(path)` from Chat's panel, any of its instances, or none):
//
//   GET    records?group=G       the group's records, newest first ([])          History's host: records.list
//   GET    records/<id>          one, or null                                     records.get
//   POST   records               {record}: one written whole -> it, as kept       records.save
//   DELETE records/<id>          one removed -> {id}                              records.delete
//   GET    views                 the reader's views, by name                      Chat's host: ownViews
//   GET    views/<name>          one's script (text/javascript), 404 for none     loadOwnView (galaxia.url's, a
//                                                                                 <script src>)
//   GET    chat/<agent>?group=G[&from=a&to=b]   its view (view/chat.ts): of its turns a to b, else the latest
//   GET    chat/<agent>/files?group=G[&turn=n][&cwd=D]   a turn's files and commands (view/files.ts), its paths
//                                               read from D: {turns, turn, files, commands, home, turns_from, ...}
//   GET    chat/<agent>/changes?group=G&path=P&since=S[&cwd=D]   its calls that changed the file P since S
//                                               (seconds): {path, changes, home} (the platform's docs.changes)
//   GET    chat/<agent>/watch?group=G           its view at once and each time it changes: frames (Response.stream,
//                                               its panel's galaxia.stream), each head {view}
//
// A refusal is the SDK's: 400 {"error": "invalid", message} (no such record id, a record not one, no group), 404 a view
// that is not one. The rest of the hot path -- send, Esc, its terminal, its files -- never comes here: Chat's panel
// calls the platform for those (the system tier's `chat`); the agent's view is read through it too (agents.events,
// agents.watch_events, agents.now: system.of(galaxia), as Chat's panels are bound to no instance).
import path from "node:path";
import { Invalid, NotFound, Response, type Galaxia } from "@galaxia/app";
import { system } from "@galaxia/app/system";
import { Records, type RecordsOptions } from "./records.ts";
import { Views } from "./views.ts";
import { Chats, type ChatsOptions } from "./view/keep.ts";

/** The data folder's folders: the records', the views'. */
export const RECORDS = "records";
export const VIEWS = "views";

/** What a test changes: the records' owner, how a process is known to run, the clock (records.ts); how long an agent's
 * view is followed unasked, how soon what is kept is written (view/keep.ts). */
export type ChatOptions = RecordsOptions & { chats?: ChatsOptions; warm?: boolean };

/** The agents' views kept by the backend set up last (a test's, to close). */
export let chats: Chats | null = null;

export function setup(galaxia: Galaxia, o: ChatOptions = {}): void {
  let kept: Promise<{ records: Records; views: Views }> | null = null;
  /** The records and the views, in the data folder: opened as either is first read. */
  const open = () =>
    (kept ||= (async () => {
      const data = await galaxia.data.folder();
      return { records: new Records(path.join(data, RECORDS), o), views: new Views(path.join(data, VIEWS)) };
    })().catch((e) => {
      kept = null; // (asked again by the next request)
      throw e;
    }));

  galaxia.requests.get("records", async (_here, query) => {
    const group = String(query.group || ""); // (not `gatherer`: the platform's word, the instance's group)
    if (!group) throw new Invalid("records: whose? (?group=<group>)");
    return (await open()).records.list(group);
  });
  galaxia.requests.get("records/<id>", async (_here, _query, { id }) => (await open()).records.get(id));
  galaxia.requests.post("records", async (_here, body: { record?: unknown }) =>
    (await open()).records.put(body.record),
  );
  galaxia.requests.route("DELETE", "records/<id>", async (_here, _body, { id }) => (await open()).records.delete(id));

  const folder = galaxia.data.folder();
  folder.catch(() => {}); // (asked again by each read of it)
  const views = (chats = new Chats(system.of(galaxia).agents, folder, o.chats));
  if (o.warm !== false) void views.warm(); // the latest views kept read back as it starts (step 11b: a restart's)
  const groupOf = (here: { instance?: { gatherer?: string } } | null, query: Record<string, unknown>) => {
    const group = String(query.group || here?.instance?.gatherer || "");
    if (!group) throw new Invalid("chat: whose group? (?group=<group>)");
    return group;
  };
  const turn = (x: unknown) => (x === undefined || x === null || x === "" ? null : Math.trunc(Number(x)));
  galaxia.requests.get("chat/<agent>", async (here, query, { agent }) =>
    views.view(agent, groupOf(here as never, query), turn(query.from), turn(query.to)),
  );
  galaxia.requests.get("chat/<agent>/files", async (here, query, { agent }) =>
    views.files(agent, groupOf(here as never, query), turn(query.turn), String(query.cwd ?? "")),
  );
  galaxia.requests.get("chat/<agent>/changes", async (here, query, { agent }) =>
    views.changes(
      agent,
      groupOf(here as never, query),
      String(query.path ?? ""),
      Number(query.since ?? 0),
      String(query.cwd ?? ""),
    ),
  );
  galaxia.requests.get("chat/<agent>/watch", async (here, query, { agent }) => {
    const items = views.watch(agent, groupOf(here as never, query));
    // (frames, each {view}: its panel's galaxia.stream, over the panel's own connection)
    return Response.stream(
      (async function* () {
        for await (const [, v] of items) yield [{ view: v }, null] as [Record<string, unknown>, null];
      })(),
    );
  });

  galaxia.requests.get("views", async () => (await open()).views.names());
  galaxia.requests.get("views/<name>", async (_here, _query, { name }) => {
    const script = (await open()).views.script(name);
    if (script === null) throw new NotFound(`${name}: no such view`);
    return new Response(200, script, { "Content-Type": "text/javascript; charset=utf-8" });
  });
}
