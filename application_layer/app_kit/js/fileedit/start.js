// The panel, started -- by the app's own module, the panel's entry, once it has given its parts to edAdd: connected to
// the dashboard around it (the panel kit's Galaxia.connect()), told the actors of its group as its list has them
// (galaxia.agents.list, listed again as their states change: kept in `state.home`), the harnesses an actor can be
// started on here (agents.harnesses), the home folder (its backend's edit/home), the theme (each change also an
// "ag-theme" event, as the dashboard's page sent one), and what the page asks of it -- open-file (a file shown, at a
// line), a link to a file clicked: edShowFile, the one way a file is opened from outside -- then drawn (edMount) on
// its folder.
import { get, post, setGalaxia, setTheme, state } from "./page.js";
import { ed, edAdded, edAgentMarks, edBranches, edConflicts, edHead, edHold, edMount, edPage, edShowFile,
  edShowFolder } from "./editor.js";
import { edTree } from "./editor-tree.js";
import { edRecentStart } from "./recent.js";

const ACTORS_AGAIN = 300;        // ms after an actor's state changes that the actors are listed again (once for a burst)

export async function edStart() {
  window.ed = ed;                                    // what the editor has (editor.js's), as the browser tests read it
  edRecentStart();
  const galaxia = await Galaxia.connect();
  setGalaxia(galaxia);
  window.editor = galaxia;                           // the browser tests drive it as the page would
  const redraw = () => {
    if (ed.host) { ed.treeSig = ""; edTree(); edHead(); edBranches(); if (ed.s) { edConflicts(ed.s); edAgentMarks(ed.s); } }
  };
  // the actors of its group, as the list has them: each with its status as [kind, said]
  const status = (v) => (Array.isArray(v) ? v : v ? [String(v), String(v)] : ["idle", "Idle"]);
  const takeActors = (got) => {
    state.home = { ...state.home, gatherers: [{ name: galaxia.instance.group, agents: (got || []).map((a) => ({
      channel: a.channel, name: a.name ? { text: a.name } : null, avatar: a.avatar || null, avatar_hue: a.hue || null, cwd: a.folder || null,
      status: status(a.status), last_user_message: a.said || "", last: a.last || 0, harness: a.harness || null,
      role: a.role || null })) }] };
    redraw();
  };
  let again = null;
  const listActors = () => galaxia.agents.list({ all: true }).then(takeActors, () => {});
  listActors();
  galaxia.agents.states({ all: true }, () => {       // one changed (or came, or went): listed again, a burst once
    clearTimeout(again);
    again = setTimeout(listActors, ACTORS_AGAIN);
  });
  galaxia.agents.harnesses().then((h) => { state.home = { ...state.home, harnesses: h || [] }; redraw(); }, () => {});
  get("/api/edit/home").then((got) => {
    state.home = { ...state.home, home_dir: got.home || "" };
    if (got.home) ed.home = ed.home || got.home;
    redraw();
  }).catch(() => {});
  galaxia.ui.theme((t) => { setTheme(t); window.dispatchEvent(new Event("ag-theme")); });
  galaxia.ui.selection((sel) => { state.selected = sel ? [sel.gatherer, sel.channel] : null; });
  galaxia.intents.on("open-file", (d) => { if (d && d.path) edShowFile(String(d.path), Number(d.line) || 0); });
  // a link to a file clicked in Chat (the app's [[links]], `ag://<app>/file/<its absolute path>#L<line>`): shown, at
  // its line -- the path absolute, whether or not the link keeps its first "/" -- and one to a folder (the Files app's
  // `folder/<path...>`), or a file's link to one, shown in the tree
  galaxia.links.onOpen((form, values, part) => {
    const linked = String((values && values.path) || "");
    const path = linked.startsWith("/") ? linked : `/${linked}`;
    const line = /^L?(\d+)$/i.exec(String(part || ""));
    if (!linked) return;
    if (form === "folder/<path...>") edShowFolder(path);
    else edShowFile(path, line ? Number(line[1]) : 0);
  });
  galaxia.ui.onMessage((m) => {                      // its backend's: the mode or on_disk set (here or elsewhere), a file to show
    if (m && m.mode) { ed.mode = m.mode; edHead(); }
    if (m && m.on_disk) { ed.onDisk = m.on_disk; edHold(); edHead(); }
    if (m && m.show && m.show.path) edShowFile(String(m.show.path), Number(m.show.line) || 0);   // an agent's <app>_open
    for (const f of edAdded.message) f(m);
  });
  get("/api/mode").then((got) => { ed.mode = got.mode; edHead(); }).catch(() => {});
  get("/api/on_disk").then((got) => { ed.onDisk = got.on_disk; edHold(); edHead(); }).catch(() => {});
  // the page going: its backend told it has no file open here any more (the file's own close tells it too, as it can)
  window.addEventListener("pagehide", () => { post("/api/edit/opened", { page: edPage, all: true }, true).catch(() => {}); });
  edMount();
  document.body.dataset.ready = "1";
}
