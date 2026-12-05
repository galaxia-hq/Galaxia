// Under the Chat view's conversation, above what the agent asks: what runs in the background -- a section folded to its
// heading ("● 3 background tasks running"), opened by a click to its tasks, each a row as a command is: its dot, what
// kind it is and what it is for, opened to when it started, its last sign of life and the file it writes to -- and the
// actor's artifacts, a section folded to its heading ("3 artifacts") the same way, its list drawn by their own component
// (`artifacts`, `count` of them). Nothing while neither has anything.
import type { ReactNode } from "react";
import { ago, firstLine, plural } from "@galaxia/ui/format";
import { TASK_KINDS } from "./side/marks";
import type { Task } from "./side/Side";
import { useSide } from "./side/store";

export function Below({
  tasks,
  artifacts = null,
  count = 0,
}: {
  tasks: Task[];
  /** the actor's artifacts, as their own component draws them; and how many */
  artifacts?: ReactNode;
  count?: number;
}) {
  if (!tasks.length && !count) return null;
  return (
    <div className="fl-below">
      <Background tasks={tasks} />
      {count ? <Artifacts count={count}>{artifacts}</Artifacts> : null}
    </div>
  );
}

function Artifacts({ count, children }: { count: number; children: ReactNode }) {
  const open = useSide((s) => s.artOpen);
  return (
    <section className={"fl-sec art-sec" + (open ? " open" : "")}>
      <button
        type="button"
        className="fl-h"
        aria-expanded={open ? "true" : "false"}
        title={open ? "Fold the artifacts" : "Show the artifacts"}
        onClick={() => useSide.getState().openArtifacts(!open)}
      >
        <span className="tw" aria-hidden="true">
          {open ? "▼" : "▶"}
        </span>
        <span>{plural(count, "artifact")}</span>
      </button>
      {open ? (
        <div className="fl-scroll" data-keep="files-art">
          {children}
        </div>
      ) : null}
    </section>
  );
}

function Background({ tasks }: { tasks: Task[] }) {
  const open = useSide((s) => s.bgOpen);
  if (!tasks.length) return null;
  const head = (
    <button
      type="button"
      className="fl-h"
      aria-expanded={open ? "true" : "false"}
      title={open ? "Fold the background tasks" : "Show the background tasks"}
      onClick={() => useSide.getState().openBackground(!open)}
    >
      <span className="tw" aria-hidden="true">
        {open ? "▼" : "▶"}
      </span>
      <span className="mark" aria-hidden="true" />
      <span>{`${plural(tasks.length, "background task")} running`}</span>
    </button>
  );
  if (!open) return <section className="fl-sec bg-sec">{head}</section>;
  return (
    <section className="fl-sec bg-sec open">
      {head}
      <div className="fl-scroll" data-keep="files-bg">
        {tasks.map((t) => (
          <div key={t.id} className="fl-cmd">
            <span className="g bg">●</span>
            <details id={`fl-bg-${t.id}`}>
              <summary>
                <span className="kind">{TASK_KINDS[t.kind] || t.kind}</span>
                {firstLine(t.label || t.id, 140)}
              </summary>
              <div className="fl-bg-meta">
                {"started "}
                <span data-ago={t.started || ""}>{ago(t.started)}</span>
                {t.active && t.active - (t.started || 0) > 2 && !t.event ? (
                  <span>
                    {" · active "}
                    <span data-ago={t.active}>{ago(t.active)}</span>
                  </span>
                ) : null}
              </div>
              {t.event ? (
                <div className="fl-bg-meta">
                  {"last event "}
                  <span data-ago={t.event_at || ""}>{ago(t.event_at)}</span>
                  {": "}
                  <span>{t.event}</span>
                </div>
              ) : null}
              {t.output ? (
                <div className="fl-bg-meta">
                  {"writes to "}
                  <span className="p">{t.output}</span>
                </div>
              ) : null}
            </details>
          </div>
        ))}
      </div>
    </section>
  );
}
