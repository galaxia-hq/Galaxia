// What an actor still runs, as its row and its card say it: the tasks it waits on ("2 in background · Run the tests"),
// and those it left running once its work was done -- a server, a preview (`waited_on` false) -- a line of their own
// ("1 left running · Serve the docs preview"), since the actor is idle, not at work, while only those run.

/** A task as the home lists it (AgentAPI's TaskRunning): what of it the lines say. */
export type Bg = { id: string; kind?: string | null; label?: string | null; waited_on?: boolean | null };

/** One line a kind: its words, whether it is the left-running one's, and its tasks. */
export type BgLine = { text: string; left: boolean; tasks: Bg[] };

export function bgLines(bg: readonly Bg[]): BgLine[] {
  const line = (tasks: Bg[], what: string, left: boolean): BgLine => ({
    text: `${tasks.length} ${what} · ${tasks.map((t) => t.label || t.id).join(", ")}`,
    left,
    tasks,
  });
  const waited = bg.filter((t) => t.waited_on !== false);
  const left = bg.filter((t) => t.waited_on === false);
  return [
    ...(waited.length ? [line(waited, "in background", false)] : []),
    ...(left.length ? [line(left, "left running", true)] : []),
  ];
}
