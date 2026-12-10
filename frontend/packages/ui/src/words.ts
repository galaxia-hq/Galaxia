// An agent's words, as Chat and the page's list say them alike: what a turn's file was to it (FILE_KINDS: its kind's
// word and colour), a background task's kind (TASK_KINDS), and what a permission it asks is for (permissionVerb: by its
// call's shape, as its harness reads it -- data.py's `view`).

/** Each kind of a turn's file: its word, and its colour. */
export const FILE_KINDS: Record<string, [string, string]> = {
  read: ["read", "var(--s1)"],
  hit: ["search hit", "var(--s4)"],
  edit: ["edited", "var(--s2)"],
  write: ["written", "var(--s3)"],
  delete: ["deleted", "var(--critical)"],
};

/** Each kind of a task running in the background: its word. */
export const TASK_KINDS: Record<string, string> = {
  command: "Command",
  agent: "Agent",
  monitor: "Monitor",
  workflow: "Workflow",
  call: "Tool call",
};

/** What a permission is for, after "asks to", by the call's shape. */
const PERMISSION_VERBS: Record<string, string> = {
  shell: "run a command",
  edit: "edit a file",
  write: "write a file",
  patch: "change files",
  read: "read a file",
  search: "search files",
  web: "use the web",
  agent: "start an agent",
  skill: "use a skill",
};
/** What a permission is for (`ask`: what the agent asks, its call's `view`), else "use <title>": the call as it is
 * named (`title`, Chat's title of the call; the list's, the tool's name). */
export function permissionVerb(ask: { view?: unknown; tool?: string | null }, title?: string): string {
  const v = (ask.view || {}) as { shape?: string };
  return (v.shape && PERMISSION_VERBS[v.shape]) || `use ${title || ask.tool || "a tool"}`;
}
