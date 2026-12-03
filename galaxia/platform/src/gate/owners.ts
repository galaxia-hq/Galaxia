// Which part answers each call of the apps' contract (DESIGN.md, step 15, section 2, rule 5: every call answered by
// exactly one part, or by the page), and the phase of the port that brings it -- what a call no part answers yet is
// told ("not here yet": the TypeScript platform is built part by part, each phase registering its part's answers with
// the gate). A call whose `where` is "panel" is the page's (postMessage): never the platform's.

export { notHereYet, PHASES } from "../shared/phases.ts";

/** call -> the part that answers it, where it is not its prefix's (PREFIXES). */
const CALLS: Readonly<Record<string, string>> = {
  "agents.attached": "places",
  "agents.attach": "places",
  "agents.detach": "places",
  "agents.save": "reader",
  "instances.list": "places",
  "instances.close": "places",
  "home.read": "home",
  "home.watch": "home",
  "home.seen": "reader",
  "apps.list": "home",
  "apps.open": "places",
  "apps.start": "apps", // (an app opened with an agent of its own: app_agents.py's, apps/')
  "apps.close": "places",
  "apps.rename": "places",
  "apps.sleep": "places",
  "apps.watch": "apps",
  "apps.handle": "apps",
  "apps.choose": "apps", // (an app's choices and settings: app_settings.json, apps/' -- as POST /api/apps/settings)
  "groups.hide": "reader",
};

/** a call's prefix -> the part that answers its calls (CALLS: those that are another's) */
const PREFIXES: Readonly<Record<string, string>> = {
  agents: "agents",
  history: "agents",
  config: "agents",
  events: "apps",
  tools: "apps",
  notices: "apps",
  panels: "apps",
  data: "apps",
  settings: "apps",
  badges: "apps",
  status: "apps",
  contributions: "apps",
  commands: "apps",
  notify: "apps",
  layout: "apps",
  docs: "docs",
  groups: "places",
  folders: "places",
  tasks: "places",
  apps: "installer",
  requests: "apps",
};

/** The part that answers `call` (null: the page's, or no call of the contract). */
export function ownerOf(call: string): string | null {
  return CALLS[call] ?? PREFIXES[call.split(".")[0]] ?? null;
}
