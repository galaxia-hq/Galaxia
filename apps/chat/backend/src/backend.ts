// Chat's backend (DESIGN.md "Apps: plan" G.2): what only Chat keeps, moved into it from the server -- the History view's
// records (records.ts; extracts.py's) and the reader's own chat views (views.ts; galaxia_home.py's) -- kept in Chat's
// own data folder, <home>/galaxia/apps/chat/data/ (records/, views/), what <home>/galaxia/ held of them copied in once
// (copied.ts). `setup(galaxia)` registers what it answers on the `galaxia` object (connect()'s, in main.ts, or a test's
// FakeGalaxia's): its panel's requests, each a route, none needing an instance (`galaxia.request(path)` from Chat's
// panel, any of its instances):
//
//   GET    records?group=G       the group's records, newest first ([])          History's host: records.list
//   GET    records/<id>          one, or null                                     records.get
//   POST   records               {record}: one written whole -> it, as kept       records.save
//   DELETE records/<id>          one removed -> {id}                              records.delete
//   GET    views                 the reader's views, by name                      Chat's host: ownViews
//   GET    views/<name>          one's script (text/javascript), 404 for none     loadOwnView (galaxia.url's, a
//                                                                                 <script src>)
//
// A refusal is the SDK's: 400 {"error": "invalid", message} (no such record id, a record not one), 404 a view that is
// not one. The hot path -- an agent's view, send, Esc, its terminal, its files -- never comes here: Chat's panel calls
// the dashboard for those (the system tier's `chat`).
import path from "node:path";
import { Invalid, NotFound, Response, type Galaxia } from "@galaxia/app";
import { copyOnce } from "./copied.ts";
import { Records, type RecordsOptions } from "./records.ts";
import { Views } from "./views.ts";

/** The data folder's folders: the records', the views'. */
export const RECORDS = "records";
export const VIEWS = "views";

/** What a test changes: the records' owner, how a process is known to run, the clock (records.ts). */
export type ChatOptions = RecordsOptions;

export function setup(galaxia: Galaxia, o: ChatOptions = {}): void {
  let kept: Promise<{ records: Records; views: Views }> | null = null;
  /** The records and the views, in the data folder, what was kept before copied in first: once, as it is first read. */
  const open = () =>
    (kept ||= (async () => {
      const [data, home] = await Promise.all([galaxia.data.folder(), galaxia.data.home()]);
      copyOnce(home, data);
      return { records: new Records(path.join(data, RECORDS), o), views: new Views(path.join(data, VIEWS)) };
    })().catch((e) => {
      kept = null; // (asked again by the next request)
      throw e;
    }));

  galaxia.requests.get("records", async (_here, query) => {
    const group = String(query.group || ""); // (not `gatherer`: the dashboard's word, the instance's group)
    if (!group) throw new Invalid("records: whose? (?group=<group>)");
    return (await open()).records.list(group);
  });
  galaxia.requests.get("records/<id>", async (_here, _query, { id }) => (await open()).records.get(id));
  galaxia.requests.post("records", async (_here, body: { record?: unknown }) =>
    (await open()).records.put(body.record),
  );
  galaxia.requests.route("DELETE", "records/<id>", async (_here, _body, { id }) => (await open()).records.delete(id));

  galaxia.requests.get("views", async () => (await open()).views.names());
  galaxia.requests.get("views/<name>", async (_here, _query, { name }) => {
    const script = (await open()).views.script(name);
    if (script === null) throw new NotFound(`${name}: no such view`);
    return new Response(200, script, { "Content-Type": "text/javascript; charset=utf-8" });
  });
}
