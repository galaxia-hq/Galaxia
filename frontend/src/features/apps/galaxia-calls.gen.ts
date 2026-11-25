// The calls a panel makes and the handlers it registers, as the page answers them (features/apps/calls.ts), generated
// from galaxia_app's definition by scripts/gen-kit.mjs: `pnpm gen:kit` writes it again, and `pnpm check:kit` fails
// when it is stale. Not edited by hand.

export interface CallDef {
  where: "both" | "panel";
  /** its parameters, in order: "?" ends an optional one */
  params: readonly string[];
  /** the manifest's capability it needs, if any */
  capability: string | null;
  /** answered by a stream of items */
  stream: boolean;
}
export interface HandlerDef {
  as: string;
  key: string | null;
  params: readonly string[];
  answers: boolean;
}

export const PROTOCOL = "1.3";
export const CALLS: Readonly<Record<string, CallDef>> = {
  "agents.attached": { where: "both", params: [], capability: null, stream: false },
  "agents.list": { where: "both", params: ["all?"], capability: null, stream: false },
  "agents.harnesses": { where: "both", params: [], capability: null, stream: false },
  "agents.attach": { where: "both", params: ["channel"], capability: null, stream: false },
  "agents.detach": { where: "both", params: ["channel"], capability: null, stream: false },
  "agents.state": { where: "both", params: ["channel"], capability: null, stream: false },
  "agents.states": { where: "both", params: ["all?"], capability: null, stream: true },
  "agents.send": {
    where: "both",
    params: ["channel", "text", "cid?", "cols?", "rows?", "fullscreen?", "group?"],
    capability: "message_agents",
    stream: false,
  },
  "agents.answer": {
    where: "both",
    params: ["channel", "call", "choice"],
    capability: "message_agents",
    stream: false,
  },
  "agents.interrupt": { where: "both", params: ["channel"], capability: "message_agents", stream: false },
  "agents.transcript": {
    where: "both",
    params: ["channel", "after?", "before?", "group?"],
    capability: "transcript",
    stream: false,
  },
  "agents.start": {
    where: "both",
    params: ["text", "name?", "harness?", "model?", "folder?", "attach?"],
    capability: "message_agents",
    stream: false,
  },
  "events.read": { where: "both", params: ["types", "after?", "channel?", "limit?"], capability: null, stream: false },
  "events.subscribe": { where: "both", params: ["types", "after?", "channel?"], capability: null, stream: true },
  "events.insert": { where: "both", params: ["events", "channel?"], capability: null, stream: false },
  "tools.call": { where: "both", params: ["tool", "args"], capability: null, stream: false },
  "notices.send": {
    where: "both",
    params: ["title", "text?", "key?", "show?", "where?"],
    capability: "notify",
    stream: false,
  },
  "notices.clear": { where: "both", params: ["which"], capability: "notify", stream: false },
  "docs.listing": { where: "both", params: ["dir", "root", "since?"], capability: "docs", stream: false },
  "docs.about": { where: "both", params: ["path", "root"], capability: "docs", stream: false },
  "docs.create": { where: "both", params: ["path", "root", "folder?"], capability: "docs", stream: false },
  "docs.files": { where: "both", params: ["dir", "root"], capability: "docs", stream: false },
  "docs.open": { where: "both", params: ["path", "root", "client", "hold?"], capability: "docs", stream: true },
  "docs.edit": { where: "both", params: ["path", "root", "update"], capability: "docs", stream: false },
  "docs.aware": { where: "both", params: ["path", "root", "update"], capability: "docs", stream: false },
  "docs.hold": { where: "both", params: ["path", "root", "how"], capability: "docs", stream: false },
  "docs.state": { where: "both", params: ["path", "root"], capability: "docs", stream: false },
  "docs.view": { where: "both", params: ["path", "root", "channel?"], capability: "docs", stream: false },
  "docs.put": {
    where: "both",
    params: ["path", "root", "seen", "wanted", "by", "how"],
    capability: "docs",
    stream: false,
  },
  "docs.save": { where: "both", params: ["path", "root"], capability: "docs", stream: false },
  "docs.settle": {
    where: "both",
    params: ["path", "root", "conflict", "take", "text?", "theirs?", "mine?"],
    capability: "docs",
    stream: false,
  },
  "docs.clear_zone": { where: "both", params: ["path", "root"], capability: "docs", stream: false },
  "docs.branches": { where: "both", params: ["root"], capability: "docs", stream: false },
  "docs.approve": { where: "both", params: ["session", "on"], capability: "docs", stream: false },
  "docs.decide": { where: "both", params: ["session", "path", "take"], capability: "docs", stream: false },
  "docs.changes": { where: "both", params: ["channel", "path", "since", "cwd?"], capability: "docs", stream: false },
  "docs.writers": { where: "both", params: ["dirs", "since"], capability: "docs", stream: false },
  "settings.get": { where: "both", params: [], capability: null, stream: false },
  "ui.selection": { where: "panel", params: [], capability: null, stream: true },
  "ui.actors": { where: "panel", params: [], capability: "actors", stream: true },
  "ui.theme": { where: "panel", params: [], capability: null, stream: true },
  "ui.focus": { where: "panel", params: ["channel"], capability: null, stream: false },
  "ui.show": { where: "panel", params: ["channel"], capability: "message_actors", stream: false },
  "ui.on_message": { where: "panel", params: [], capability: null, stream: true },
  "ui.intent": { where: "panel", params: ["kind", "data?"], capability: null, stream: false },
  "ui.link": { where: "panel", params: ["href"], capability: null, stream: false },
  "ui.native_place": { where: "panel", params: ["place"], capability: "native_view", stream: false },
  "ui.native_release": { where: "panel", params: [], capability: "native_view", stream: false },
  "ui.native_stills": { where: "panel", params: [], capability: "native_view", stream: true },
  "ui.native_drawn": { where: "panel", params: ["target"], capability: "native_view", stream: false },
  "ui.spelling_check": { where: "panel", params: ["word"], capability: null, stream: false },
  "ui.spelling_learn": { where: "panel", params: ["word"], capability: null, stream: false },
  "ui.close": { where: "panel", params: [], capability: null, stream: false },
  "ui.request_focus": { where: "panel", params: [], capability: null, stream: false },
  "instances.close": { where: "both", params: [], capability: null, stream: false },
  "agents.view": { where: "both", params: ["channel", "group?", "detail?"], capability: "chat", stream: true },
  "agents.detail": { where: "both", params: ["channel", "group?"], capability: "chat", stream: false },
  "agents.upload": { where: "both", params: ["data", "type?", "name?"], capability: "chat", stream: false },
  "agents.terminal": {
    where: "both",
    params: ["channel", "cols", "rows", "open?", "fullscreen?", "group?"],
    capability: "chat",
    stream: true,
  },
  "agents.type": { where: "both", params: ["channel", "data"], capability: "chat", stream: false },
  "agents.resize": { where: "both", params: ["channel", "cols", "rows"], capability: "chat", stream: false },
  "agents.files": { where: "both", params: ["channel", "group?", "turn?", "cwd?"], capability: "chat", stream: false },
  "agents.file_changes": {
    where: "both",
    params: ["channel", "path", "since", "group?", "cwd?"],
    capability: "chat",
    stream: false,
  },
  "agents.image": { where: "both", params: ["row", "call", "group?"], capability: "chat", stream: false },
  "agents.history": {
    where: "both",
    params: ["channel", "first", "last?", "group?"],
    capability: "chat",
    stream: false,
  },
  "agents.context": { where: "both", params: ["read", "group?"], capability: "chat", stream: false },
  "agents.rename": {
    where: "both",
    params: ["channel", "name", "group?", "harness?", "cwd?"],
    capability: "chat",
    stream: false,
  },
  "agents.close": { where: "both", params: ["channel"], capability: "chat", stream: false },
  "agents.reopen": {
    where: "both",
    params: ["channel", "cols?", "rows?", "fullscreen?", "group?"],
    capability: "chat",
    stream: false,
  },
  "agents.discard": { where: "both", params: ["channel"], capability: "chat", stream: false },
  "history.outline": { where: "both", params: ["group?", "channel?", "after?"], capability: "chat", stream: false },
  "history.event": { where: "both", params: ["row", "group?"], capability: "chat", stream: false },
  "history.search": { where: "both", params: ["q", "group?", "channel?"], capability: "chat", stream: false },
  "history.build": { where: "both", params: ["channel", "group?"], capability: "chat", stream: false },
  "history.export": { where: "both", params: ["rows", "format?", "group?"], capability: "chat", stream: false },
  "history.complete": {
    where: "both",
    params: ["rows", "instruction", "request?", "purpose?", "group?"],
    capability: "chat",
    stream: false,
  },
  "history.job": { where: "both", params: ["job", "wait?"], capability: "chat", stream: false },
  "history.stop": { where: "both", params: ["job"], capability: "chat", stream: false },
  "history.save": {
    where: "both",
    params: ["kind", "made", "target", "directory?", "harness?", "version?"],
    capability: "chat",
    stream: false,
  },
};
export const HANDLERS: Readonly<Record<string, HandlerDef>> = {
  panel_tool: { as: "tools.handle", key: "tool", params: ["tool", "args", "caller"], answers: true },
  settings_changed: { as: "settings.on_change", key: null, params: ["settings"], answers: false },
  notice_opened: { as: "notices.on_open", key: null, params: ["where", "id"], answers: false },
  intent: { as: "intents.on", key: "kind", params: ["kind", "data"], answers: false },
  link: { as: "links.on_open", key: null, params: ["form", "values", "part?"], answers: false },
};
