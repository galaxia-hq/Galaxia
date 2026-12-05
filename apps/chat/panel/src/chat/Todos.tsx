// (step 30) THE ACTOR'S OWN LIST of what it plans to do -- its task tools' (Claude Code's TaskCreate, TaskUpdate and
// TodoWrite; Codex's update_plan), as its state keeps it (the Actor's `todos`, `todos_at`) -- under the latest turn, as a
// terminal shows it under its spinner. At work, each item: done (dimmed, ticked), at work (what it says as it does it),
// to do; a long list folded to the item at work and those around it, "show all" for the rest. Its turn over, one quiet
// line ("Tasks · 3 of 5 done"), opened by a click. Shown only in a turn that changed the list (`todos_at` since the
// turn began): a list left from an earlier turn is not this one's.
import { useState } from "react";
import { useChat } from "./context";
import type { Actor } from "./types";

/** One item, as the state keeps it (AgentAPI's TodoItem). */
export interface TodoItem {
  id: string;
  text: string;
  active_form: string | null;
  status: string;
}

/** The most items shown of a long list at work, folded. */
export const TODOS_SHOWN = 6;

/** The actor's list, if a turn that began at `since` changed it (null: none to show). */
export function todosOf(info: Actor | null | undefined, since: number | null | undefined): TodoItem[] | null {
  const a = (info || {}) as { todos?: TodoItem[] | null; todos_at?: number | null };
  const items = Array.isArray(a.todos) ? a.todos : [];
  if (!items.length || !a.todos_at || !since || a.todos_at < since) return null;
  return items;
}

/** The items shown of a list folded: TODOS_SHOWN of them, round the first at work (else the first to do). */
export function shownOf(items: TodoItem[]): { from: number; to: number } {
  if (items.length <= TODOS_SHOWN) return { from: 0, to: items.length };
  const at = items.findIndex((i) => i.status === "in_progress");
  const next =
    at >= 0
      ? at
      : Math.max(
          0,
          items.findIndex((i) => i.status !== "completed"),
        );
  const from = Math.max(0, Math.min(next - 2, items.length - TODOS_SHOWN));
  return { from, to: from + TODOS_SHOWN };
}

const MARKS: Record<string, string> = { completed: "\u2714", in_progress: "\u25FC", pending: "\u25FB" };

/** One item: what it says as it does it while the actor is at work on it (`live`), else what it is. */
function Item({ i, live }: { i: TodoItem; live: boolean }) {
  const atWork = live && i.status === "in_progress";
  return (
    <li className={"todo " + i.status}>
      <span className="todo-mark" aria-hidden="true">
        {MARKS[i.status] || MARKS.pending}
      </span>
      <span className="todo-text">{atWork && i.active_form ? i.active_form : i.text}</span>
    </li>
  );
}

/** The list under the latest turn: whole (folded when long) while the actor is at work (`live`); its turn over, one
 * line that opens it. */
export function Todos({ since, live }: { since: number | null | undefined; live: boolean }) {
  const { feed } = useChat();
  const [open, setOpen] = useState(false);
  const items = todosOf(feed.info, since);
  if (!items) return null;
  const done = items.filter((i) => i.status === "completed").length;
  const count = `${done} of ${items.length} done`;
  if (!live && !open)
    return (
      <div className="fl-todos over">
        <button type="button" className="todos-line" aria-expanded="false" onClick={() => setOpen(true)}>
          {`Tasks \u00b7 ${count}`}
        </button>
      </div>
    );
  const whole = open || items.length <= TODOS_SHOWN;
  const { from, to } = whole ? { from: 0, to: items.length } : shownOf(items);
  return (
    <div className={"fl-todos" + (live ? "" : " over")}>
      {!live ? (
        <button type="button" className="todos-line" aria-expanded="true" onClick={() => setOpen(false)}>
          {`Tasks \u00b7 ${count}`}
        </button>
      ) : null}
      <ul aria-label={`Tasks, ${count}`}>
        {items.slice(from, to).map((i) => (
          <Item key={i.id} i={i} live={live} />
        ))}
      </ul>
      {!whole ? (
        <button type="button" className="todos-more" onClick={() => setOpen(true)}>
          {`${count} \u00b7 show all ${items.length}`}
        </button>
      ) : live && open && items.length > TODOS_SHOWN ? (
        <button type="button" className="todos-more" onClick={() => setOpen(false)}>
          Show less
        </button>
      ) : null}
    </div>
  );
}
