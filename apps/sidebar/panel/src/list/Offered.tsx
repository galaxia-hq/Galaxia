// (1.4) What apps add to an actor's row (the contribution point actor.row; the interface's README, "Contributions"),
// until the Sidebar is an app that draws it: "⋯", the commands they offer in its menu -- each run by its app, given the
// actor (its channel and group) alone -- and the badges they set on it, beside its face. And a task's row's "⋯" (the
// point task), given the task alone.
import type { ReactNode } from "react";
import type { Offered } from "../frame/contributions";
import { Html } from "../page/PageNode";
import type { ListHost } from "./host";
import { PageMenu } from "./Menus";
import type { TaskRow } from "./rows";
import type { Actor, Gatherer } from "./types";

/** (1.4) "⋯": what apps offer in an actor's menu (the contribution point actor.row) -- none, no button. Each item the
 * app's command, run by its app, given the actor (its channel and group) alone. */
export function offeredButton(host: ListHost, g: Gatherer, a: Actor, status: string): ReactNode {
  const items = host.contributed(g, a, status);
  return items.length ? <OfferedMenu key="offered" host={host} g={g} a={a} status={status} /> : null;
}
function OfferedMenu({ host, g, a, status }: { host: ListHost; g: Gatherer; a: Actor; status: string }) {
  return (
    <PageMenu
      host={host}
      trigger={{
        className: "row-more",
        "data-pop": `offered:${g.name}:${a.channel}`,
        title: "Apps' commands",
        "aria-label": "Apps' commands",
      }}
      menu={() => {
        const items = host.contributed(g, a, status);
        return {
          head: `Apps' commands for ${a.channel}`,
          items: items.map((it: Offered) => ({
            mark: host.contributionIcon(it.icon, 16) || noIcon(),
            text: it.title,
            note: it.label,
            run: () => void it.run(),
          })),
        };
      }}
    >
      <Html node={host.icon("more", 14)} />
    </PageMenu>
  );
}
/** (1.4) "⋯": what apps offer in a task's menu (the contribution point task) -- none, no button. Each item the app's
 * command, run by its app, given the task (its group, its id as layout.show names it, "t<n>", and its actors' channels)
 * alone. */
export function taskOfferedButton(host: ListHost, g: Gatherer, r: TaskRow): ReactNode {
  return host.taskContributed(g, r).length ? <TaskOfferedMenu key="offered" host={host} g={g} r={r} /> : null;
}
function TaskOfferedMenu({ host, g, r }: { host: ListHost; g: Gatherer; r: TaskRow }) {
  return (
    <PageMenu
      host={host}
      trigger={{
        className: "row-more",
        "data-pop": `offered:${g.name}:task:${r.t.id}`,
        title: "Apps' commands",
        "aria-label": "Apps' commands",
      }}
      menu={() => ({
        head: `Apps' commands for ${r.name}`,
        items: host.taskContributed(g, r).map((it: Offered) => ({
          mark: host.contributionIcon(it.icon, 16) || noIcon(),
          text: it.title,
          note: it.label,
          run: () => void it.run(),
        })),
      })}
    >
      <Html node={host.icon("more", 14)} />
    </PageMenu>
  );
}
const noIcon = (): Node => Object.assign(document.createElement("span"), { className: "c-none" });
/** (1.4) The badges apps set on an actor, beside its face: each its value, what it is and its app on a pointer. */
export function Badges({ host, g, a }: { host: ListHost; g: Gatherer; a: Actor }) {
  const bs = host.badges(g, a);
  if (!bs.length) return null;
  return (
    <span className="c-badges">
      {bs.map((b) => (
        <span
          key={`${b.app} ${b.badge}`}
          className="c-badge"
          data-app={b.app}
          data-badge={b.badge}
          title={`${b.label} · ${b.title}${b.tip ? `\n${b.tip}` : ""}`}
        >
          {host.contributionIcon(b.icon, 11) ? <Html node={host.contributionIcon(b.icon, 11)!} /> : null}
          {b.value}
        </span>
      ))}
    </span>
  );
}
