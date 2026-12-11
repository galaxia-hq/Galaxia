// THE RAIL'S TILES (rail-model.ts's RTile): an actor's -- its avatar, its status's dot at its corner, its name in small
// under it, its bookmark and × over its corners while hovered -- a task's (an app with its own agents: its app's face,
// as an app's tile; no app shown, its lead's face and how many it holds) and an app's in no task. Pressed: shown (Shift+click selects an actor with others); dragged: put in a folder, or
// (a task's, an app's) another item dropped on it put in its task. A tile is a box (`.r-actor`, what is dragged and
// dropped on) holding its main button (`.r-main`: its picture and name) and, beside it, its own buttons -- bookmark, ×,
// a selected actor's check -- as a list's row does: no button inside another.
import type { MouseEvent } from "react";
import { Html } from "../page/PageNode";
import { titleOf } from "./groups";
import { Face } from "./Parts";
import type { RActor, RApp, RTask } from "./rail-model";
import type { RailHost } from "./Rail";
import { actorSave, closeButton, drags, minimizeButton, PickCheck, saveButton } from "./RowViews";
import { appItem } from "@galaxia/ui/home/keys";
import { appTitle } from "./tasks";

export function ActorTile({ n, host }: { n: RActor; host: RailHost }) {
  const { g, a, name: nm } = n,
    [cls, label] = n.status;
  const snap = host.snapshot,
    t = titleOf(g);
  const drag = snap || n.coordinator ? {} : drags(host, (ev) => host.dragActor(ev, g, a));
  const close =
    n.close &&
    closeButton(
      host,
      n.close === "close" ? "Close this session, even mid-turn" : "Never started · remove it from the list",
      "Close session",
      () => host.closeActor(g, a, n.close!),
    );
  return (
    <div
      className={"r-actor" + (n.picked ? " picked" : "")}
      data-card={n.card}
      data-open={n.open ? "true" : undefined}
      data-current={n.current ? "true" : undefined}
      {...drag}
    >
      <button
        className="r-main"
        type="button"
        aria-current={n.current ? "true" : "false"}
        aria-label={`${nm.text}, in ${t}: ${label}`}
        // where there is no hovering (a touch screen), the card's words as its title
        title={host.hovers() ? undefined : `${nm.text}\n${label} · ${host.ago(a.last)} · ${t}`}
        onClick={(ev: MouseEvent) => {
          host.cardHide(ev);
          if (ev.shiftKey && !snap && !n.coordinator) {
            ev.preventDefault();
            host.togglePick(g, a);
            return;
          }
          host.pick(g.name, a.channel, ev);
        }}
        onContextMenu={(ev) => host.pickBeside(g.name, a.channel, ev)}
      >
        <span className="r-pic">
          <Face host={host} a={a} />
          {label !== "Building" ? <i className={`rd ${cls}`} aria-hidden="true" /> : null}
        </span>
        <span className={"r-name" + (nm.cls === "none" ? " none" : "")} aria-hidden="true">
          {nm.text}
        </span>
      </button>
      {/* the list's bookmark and ×, in the corners over its avatar: shown while hovered, in focus or the one shown */}
      {actorSave(host, g, a, n.saved)}
      {!snap && (n.current || n.open)
        ? minimizeButton(host, "Minimize agent", () => host.minimize(g.name, a.channel))
        : null}
      {close || null}
      {n.checked ? <PickCheck host={host} g={g} a={a} name={nm.text} /> : null}
    </div>
  );
}

export function TaskTile({ n, host }: { n: RTask; host: RailHost }) {
  const { g, t, faceApp: app } = n,
    [cls, label] = n.status;
  const gt = titleOf(g);
  const drag = n.first && !n.coordinator ? drags(host, (ev) => host.dragItems(ev, g, n.items)) : {};
  return (
    <div
      className="r-actor r-task"
      data-card={n.card}
      data-open={n.open ? "true" : undefined}
      data-current={n.current ? "true" : undefined}
      {...drag}
    >
      <button
        className="r-main"
        type="button"
        aria-current={n.current ? "true" : "false"}
        aria-label={`${n.name}, a task of ${n.what || "nothing"}, in ${gt}: ${label}`}
        title={host.hovers() ? undefined : `${n.name}\n${n.what} · ${label} · ${gt}`}
        onClick={(ev) => {
          host.cardHide(ev);
          if (app && !n.appShown && !ev.metaKey && !ev.ctrlKey) host.selectApp(g.name, app, ev);
          else host.openTask(g.name, t.id, ev);
        }}
      >
        <span className="r-pic">
          {n.faceApp ? (
            <Html node={host.appFace(n.faceApp)} />
          ) : (
            <span className="logo r-group">{n.face ? <Face host={host} a={n.face} /> : null}</span>
          )}
          {n.n > 1 && !n.faceApp ? (
            <span className="r-many" aria-hidden="true">
              {String(n.n)}
            </span>
          ) : null}
          {n.dot && label !== "Building" ? <i className={`rd ${cls}`} aria-hidden="true" /> : null}
        </span>
        <span className="r-name" aria-hidden="true">
          {n.name}
        </span>
      </button>
      {/* no bookmark: its agents go with its app -- one saved before, its filled bookmark, to unsave it */}
      {n.saved
        ? saveButton(host, true, ["", "Save the task for later"], ["Unsave the task", "Save the task for later"], () =>
            host.saveTask(g.name, t.id, false),
          )
        : null}
      {!host.snapshot && (app ? n.appShown : n.current || n.open)
        ? minimizeButton(host, app ? `Minimize ${app.app.label}` : "Minimize task", () =>
            host.minimize(g.name, app ? appItem(app.id) : `t${t.id}`),
          )
        : null}
      {host.snapshot
        ? null
        : app
          ? closeButton(host, `Close ${app.app.label}`, `Close ${app.app.label}`, () => host.closeApp(g.name, app))
          : n.closable
            ? closeButton(host, "Close the task · it reopens as it was", "Close the task", () =>
                host.closeTask(g.name, t.id),
              )
            : null}
    </div>
  );
}

export function AppTile({ n, host }: { n: RApp; host: RailHost }) {
  const { g, o, told } = n;
  const gt = titleOf(g);
  return (
    <div
      className="r-actor r-app"
      data-key={`${g.name}/${n.item}`}
      data-open={n.shown ? "true" : undefined}
      data-current={n.chosen ? "true" : undefined}
      data-card={n.card}
      {...drags(host, (ev) => host.dragItems(ev, g, [n.item]))}
    >
      <button
        className="r-main"
        type="button"
        aria-current={n.chosen ? "true" : "false"}
        aria-label={`${appTitle(o)}, an app, in ${gt}${told ? `: ${told[1]}` : ""}`}
        title={host.hovers() ? undefined : `${appTitle(o)} · ${gt}`}
        onClick={(ev) => {
          host.cardHide(ev);
          host.selectApp(g.name, o, ev);
        }}
      >
        <span className="r-pic">
          <Html node={host.appFace(o)} />
          {told ? <i className={`rd ${told[0]}`} aria-hidden="true" /> : null}
        </span>
        <span className="r-name" aria-hidden="true">
          {o.title || o.app.label}
        </span>
      </button>
      {!host.snapshot && (n.shown || n.chosen)
        ? minimizeButton(host, `Minimize ${o.app.label}`, () => host.minimize(g.name, n.item))
        : null}
      {host.snapshot
        ? null
        : closeButton(host, `Close ${o.app.label}`, `Close ${o.app.label}`, () => host.closeApp(g.name, o))}
    </div>
  );
}
