// MANAGE GROUPS and the question a change of groups asks first, as Radix's dialogs (each a <dialog>, .mg-dialog and
// .mv-dialog): focus kept in the one on top while it is open, a press outside closing it, Esc closing the one on top --
// Esc while a new folder is named closes that box, not the panel; while a change is under way, nothing closes. Every
// Esc Groups takes is its own (prevented): what is left of it, none, goes on to the page. Manage groups (model/rows.ts's
// rows): each group, its folders and actors set in by depth, each with its switch; rows dragged and dropped as the
// list's are (drag.ts), a change of group asked first. The question: what moves, from which group to which, and who
// rebuilds its context; Cancel, and the button that does it. What each does is ask.ts's.
import * as D from "@radix-ui/react-dialog";
import { StrokeIcon } from "@galaxia/ui/Icon";
import {
  useCallback,
  useEffect,
  useRef,
  useSyncExternalStore,
  type CSSProperties,
  type DragEvent,
  type ReactNode,
} from "react";
import * as A from "./ask";
import { CTX } from "./ctx";
import * as G from "./drag";
import { host } from "./host";
import * as H from "./model/home";
import { buildManage, type MgActorRow, type MgRow } from "./model/rows";
import * as R from "./model/rules";
import type { Actor, Gatherer } from "./model/types";
import * as S from "./store";

/** The icons Manage groups draws: each a path in a 16x16 box (the page's own, core/page/icons.ts). */
const ICONS = {
  x: "M4.5 4.5l7 7M11.5 4.5l-7 7",
  folder: "M1.75 4a1 1 0 0 1 1-1h3.4l1.5 1.6h5.6a1 1 0 0 1 1 1v6.65a1 1 0 0 1-1 1H2.75a1 1 0 0 1-1-1z",
  folderNew:
    "M1.75 4a1 1 0 0 1 1-1h3.4l1.5 1.6h5.6a1 1 0 0 1 1 1v6.65a1 1 0 0 1-1 1H2.75a1 1 0 0 1-1-1zM8 7.1v4M6 9.1h4",
  alone:
    "M8 4.5a1.5 1.5 0 1 1 0 3a1.5 1.5 0 1 1 0-3zM5.5 11.5c0-1.4 1.1-2.4 2.5-2.4s2.5 1 2.5 2.4M8 1.75a6.25 6.25 0 1 1 0 12.5a6.25 6.25 0 1 1 0-12.5z",
} as const;
const Icon = ({ name, size }: { name: keyof typeof ICONS; size: number }) => <StrokeIcon d={ICONS[name]} size={size} />;

/** An actor of group `g` in a task with other actors: its switch can't be had (tasks move as a whole). */
const inTaskWithOthers = (g: Gatherer, a: Actor) =>
  R.withOwn(A.RULES, g, [a.channel]).filter((c) => !H.isApp(c)).length > 1;

/** Whether this frame has the keys: the page gives them as it shows the overlay (its frame focused). */
const keysFollowed = (told: () => void) => {
  window.addEventListener("focus", told);
  window.addEventListener("blur", told);
  return () => {
    window.removeEventListener("focus", told);
    window.removeEventListener("blur", told);
  };
};
const useKeys = (): boolean => useSyncExternalStore(keysFollowed, () => document.hasFocus());

/** Manage groups, open or not, and the question over it: drawn from the store and the home -- drawn as the panel
 * starts, out of sight, and kept drawn as the home changes; its focus kept in it (Radix's modal dialog, open) only while
 * this frame has the keys. Out of sight, a change of the home taking rows out had Radix's trap focus the dialog (it
 * does when what was focused, none, is gone), and in WebKit a frame's focus() takes the keys from whichever frame has
 * them: a press followed there ended with it (the Sidebar's drags), a box typed in lost them. */
export function Groups() {
  const open = S.useGroups((s) => s.open);
  const keys = useKeys();
  const folded = S.useGroups((s) => s.folded);
  const naming = S.useGroups((s) => s.naming);
  const move = S.useGroups((s) => s.move);
  S.useGroups((s) => s.home); // (drawn again as the home changes)
  useEffect(() => host().onHome(S.homeChanged), []);
  const rows = open ? buildManage(CTX, { folded, naming, inTask: inTaskWithOthers }) : [];
  return (
    <>
      <D.Root open={open && keys} onOpenChange={(o) => !o && host().close()}>
        <D.Portal forceMount={open || undefined}>
          <D.Overlay className="mg-dim" forceMount={open || undefined}>
            {open ? (
              <D.Content
                asChild
                forceMount
                aria-describedby={undefined}
                // drawn while the overlay is out of sight too, as the panel starts: none of it focused then -- a frame's
                // focus() takes the page's own in WebKit (a box being named in the list, the settings panel) -- the
                // keyboard here once the page shows the overlay and focuses its frame
                onOpenAutoFocus={(ev) => ev.preventDefault()}
                onEscapeKeyDown={(ev) => {
                  ev.preventDefault(); // (the page's, none of it: Groups' own)
                  if (S.naming())
                    A.endNaming(false); // a new folder being named: that box closed, not the panel
                  else host().close();
                }}
              >
                <dialog open className="br-dialog mg-dialog" aria-label="Manage groups">
                  <Manage rows={rows} naming={naming} />
                </dialog>
              </D.Content>
            ) : null}
          </D.Overlay>
        </D.Portal>
      </D.Root>
      <D.Root open={!!move} onOpenChange={(o) => !o && S.askClose()}>
        <D.Portal>
          <D.Overlay className="mg-dim mv-dim">{move ? <Move ask={move} /> : null}</D.Overlay>
        </D.Portal>
      </D.Root>
    </>
  );
}

const stopIf = (busy: boolean) => (ev: Event) => {
  if (busy) ev.preventDefault();
};

/** The question a change asks first: its title, its lines, the actors that move, its note, then Cancel and its button. */
function Move({ ask }: { ask: S.MoveAsk }) {
  const submit = useRef<HTMLButtonElement>(null);
  const ready = !!ask.go && !ask.busy;
  useEffect(() => {
    if (ready) submit.current?.focus();
  }, [ready, ask]);
  const off = ask.busy || undefined;
  return (
    <D.Content
      asChild
      aria-describedby={undefined}
      onEscapeKeyDown={(ev) => {
        ev.preventDefault(); // (Groups' own: closed here, or kept while its change is under way)
        S.askClose();
      }}
      onPointerDownOutside={stopIf(ask.busy)}
      onInteractOutside={stopIf(ask.busy)}
      onOpenAutoFocus={(ev) => {
        if (!ready) return; // (its first focusable, till its button is there)
        ev.preventDefault();
        submit.current?.focus();
      }}
    >
      <dialog open className="br-dialog mv-dialog" aria-label={ask.label}>
        <form
          className="newform"
          method="dialog"
          onSubmit={(ev) => {
            ev.preventDefault();
            if (ask.go && !ask.busy) ask.go();
          }}
        >
          <div className="br-title">
            <D.Title asChild>
              <h3>{ask.title}</h3>
            </D.Title>
            <button type="button" className="x" aria-label="Close" disabled={off} onClick={() => S.askClose()}>
              <Icon name="x" size={16} />
            </button>
          </div>
          {ask.lines.map((t, i) => (
            <p key={i} className="mv-line">
              {t}
            </p>
          ))}
          {ask.names ? (
            <ul className="mv-names">
              {ask.names.shown.map((n, i) => (
                <li key={i}>{n}</li>
              ))}
              {ask.names.more ? <li className="more">{`and ${ask.names.more} more`}</li> : null}
            </ul>
          ) : null}
          {ask.note ? (
            <p className="mv-note" role="status">
              {ask.note}
            </p>
          ) : null}
          <div className="row">
            <button type="button" disabled={off} onClick={() => S.askClose()}>
              Cancel
            </button>
            {ask.go ? (
              <button ref={submit} type="submit" className="primary" disabled={off}>
                {ask.goLabel}
              </button>
            ) : null}
          </div>
        </form>
      </dialog>
    </D.Content>
  );
}

/** Where what is dragged is let go outside every group, over the panel's top line while a row is dragged. */
function OutsideDrop() {
  return (
    <div
      className="outside-drop"
      onDragEnter={(ev) => {
        if (!G.canOutside()) return;
        ev.preventDefault();
        ev.currentTarget.classList.add("drop-on");
      }}
      onDragOver={(ev) => {
        if (!G.canOutside()) return;
        ev.preventDefault();
        ev.dataTransfer.dropEffect = "move";
      }}
      onDragLeave={(ev) => {
        if (!ev.currentTarget.contains(ev.relatedTarget as Node | null)) ev.currentTarget.classList.remove("drop-on");
      }}
      onDrop={(ev) => {
        if (!G.canOutside()) return;
        ev.preventDefault();
        ev.stopPropagation();
        G.outsideDropped();
      }}
    >
      Outside every group: a group of its own
    </div>
  );
}

/** Manage groups' panel: its head (a new folder at the top, a group of its own; its ×), what it says, the place to drop
 * outside every group, then its rows. */
function Manage({ rows, naming }: { rows: MgRow[]; naming: S.Naming | null }) {
  useEffect(() => G.markDragged()); // (what is dragged, marked again on the rows drawn anew)
  return (
    <div className="newform mg-form">
      <div className="br-title">
        <D.Title asChild>
          <h3>Manage groups</h3>
        </D.Title>
        <button
          type="button"
          className="mg-new"
          title="New folder at the top (a new group)"
          onClick={() => S.startNaming(null, null, null)}
        >
          <Icon name="folderNew" size={14} />
          New folder
        </button>
        <button type="button" className="x" aria-label="Close" onClick={() => host().close()}>
          <Icon name="x" size={16} />
        </button>
      </div>
      <div className="mg-top">
        <p className="mg-say">
          Actors share context only within their group. Change a folder&apos;s or actor&apos;s group with its switch, or
          drag rows as in the list. Each change asks for confirmation.
        </p>
        {CTX.home.merged ? <OutsideDrop /> : null}
      </div>
      <div className="mg-tree">
        {rows.map((r) => (
          <Row key={r.key} r={r} naming={naming} />
        ))}
      </div>
    </div>
  );
}

/** A switch of its options (two, or one: a group at the top, or an actor on its own there, has no group around it to
 * take): `now` the one pressed; the other asks (`ask`), or, `why`, it can't be had and says why. An option is its text,
 * or [text, what it means on hover]. */
function Switch(p: {
  label: string;
  options: (string | [string, string])[];
  now: number;
  ask: () => void;
  why?: string;
}) {
  return (
    <span className="mg-switch" role="group" aria-label={p.label}>
      {p.options.map((o, i) => {
        const [text, tip] = Array.isArray(o) ? o : [o, ""],
          on = p.now === i;
        return (
          <button
            key={i}
            type="button"
            className={"mg-opt" + (on ? " on" : "")}
            aria-pressed={on ? "true" : "false"}
            disabled={on || !!p.why || undefined}
            title={p.why && !on ? p.why : tip || undefined}
            onClick={() => {
              if (!on) p.ask();
            }}
          >
            {text}
          </button>
        );
      })}
    </span>
  );
}
/** The option of taking group `g`, the one a row sits in: by its name. */
const inOf = (g: Gatherer): [string, string] => [
  H.titleOf(CTX, g),
  `Shares context with ${H.titleOf(CTX, g)}'s actors`,
];

/** A row's name, its caret first -- turned down while open, folding what is under it, and its name so too -- or, nothing
 * under it, the caret's room, so names line up. */
function Name(p: { fold: string; name: string; has: boolean; open: boolean; children: ReactNode }) {
  return (
    <span className={"mg-name" + (p.has ? " foldable" : "")} onClick={p.has ? () => S.toggle(p.fold) : undefined}>
      {p.has ? (
        <button
          type="button"
          className="mg-fold"
          aria-expanded={p.open ? "true" : "false"}
          aria-label={`${p.open ? "Fold" : "Open"} ${p.name}`}
          onClick={(ev) => {
            ev.stopPropagation();
            S.toggle(p.fold);
          }}
        >
          <span className="caret" aria-hidden="true">
            ▶
          </span>
        </button>
      ) : (
        <span className="mg-fold" aria-hidden="true" />
      )}
      {p.children}
    </span>
  );
}
/** A row's button making a folder in it (folder `id` of group `g`; null: its top), seen while the row is hovered. */
const Add = ({ g, id, name, fold }: { g: Gatherer; id: number | null; name: string; fold: string }) => (
  <button
    type="button"
    className="mg-add"
    title={`New folder in ${name}`}
    aria-label={`New folder in ${name}`}
    onClick={(ev) => {
      ev.stopPropagation();
      S.startNaming(g.name, id, fold);
    }}
  >
    <Icon name="folderNew" size={14} />
  </button>
);
/** A row's drops: what is dragged let go on it, into folder `id` of group `g` (null: its top) -- held over, opened. */
const drops = (g: Gatherer, id: number | null, open: () => void) => ({
  onDragEnter: (ev: DragEvent) => G.dropEnter(ev, g, id, open),
  onDragOver: (ev: DragEvent) => G.dropOver(ev, g, id),
  onDragLeave: (ev: DragEvent) => G.dropLeave(ev),
  onDrop: (ev: DragEvent) => G.dropDone(ev, g, id),
});

function Row({ r, naming }: { r: MgRow; naming: S.Naming | null }) {
  const depth = { "--depth": r.depth } as CSSProperties;
  const folder = <Icon name="folder" size={14} />;
  switch (r.kind) {
    case "naming":
      return naming ? (
        <div className="mg-row naming" style={depth}>
          <Name fold="" name="" has={false} open>
            {folder}
            <NamingBox key={naming.n} g={r.g} value={naming.value} />
          </Name>
        </div>
      ) : null;
    case "folder":
      return (
        <div
          className="mg-row folder"
          data-key={r.key}
          style={depth}
          draggable
          onDragStart={(ev) => G.dragFolder(ev, r.g, r.f)}
          {...drops(r.g, r.f.id, () => S.toggle(r.fold, true))}
        >
          <Name fold={r.fold} name={r.f.name} has={r.has} open={r.open}>
            {folder}
            <span>{r.f.name}</span>
          </Name>
          <Add g={r.g} id={r.f.id} name={r.f.name} fold={r.fold} />
          <Switch
            label={`${r.f.name}: its group`}
            options={[inOf(r.g), "Own group"]}
            now={0}
            ask={() => A.askOwn(r.g, r.f)}
          />
        </div>
      );
    case "group":
      return (
        <div
          className="mg-row group defines" // a group starts here
          data-key={r.key}
          style={depth}
          title={`${r.title} is its own group. Its actors share context with each other${r.outer ? `, not with ${H.titleOf(CTX, r.outer)}'s` : ""}.`}
          draggable // as the list's group row is: into a folder of another group
          onDragStart={(ev) => G.dragGroup(ev, r.g)}
          {...drops(r.g, null, () => S.toggle(r.fold, true))}
        >
          <Name fold={r.fold} name={r.title} has={r.has} open={r.open}>
            {folder}
            <b>{r.title}</b>
            <span className="mg-n">{r.says}</span>
          </Name>
          <Add g={r.g} id={null} name={r.title} fold={r.fold} />
          {r.outer ? (
            <Switch
              label={`${r.title}: its group`}
              options={[inOf(r.outer), "Own group"]}
              now={1}
              ask={() => A.askAbove(r.g)}
            />
          ) : (
            <Switch label={`${r.title}: its group`} options={["Own group"]} now={0} ask={() => {}} />
          )}
        </div>
      );
    case "actor":
      return <ActorRow r={r} />;
    case "shut":
      return (
        <div className="mg-row shut" style={depth}>
          {r.says}
        </div>
      );
    case "alone":
      return (
        <div className="mg-row group" style={depth}>
          <Name fold={r.fold} name="those on their own" has={r.has} open={r.open}>
            <Icon name="alone" size={14} />
            <b>On their own</b>
          </Name>
        </div>
      );
  }
}

/** An actor's face: its avatar, else its harness's mark (the home's harness_info), else a dot. */
function Face({ a }: { a: Actor }) {
  const src = host().avatarSrc(a.avatar);
  if (src)
    return (
      <span className="logo avatar">
        <img src={src} alt="" draggable="false" />
      </span>
    );
  const info = (CTX.home.harness_info || {})[a.harness || ""];
  const mark = info && info.mark && /^\s*<svg[\s>]/.test(info.mark) ? info.mark : null;
  return mark ? (
    <span
      className="logo harness"
      role="img"
      aria-label={info?.label || a.harness || ""}
      dangerouslySetInnerHTML={{ __html: mark }}
    />
  ) : (
    <span className="logo none" aria-hidden="true" />
  );
}

/** An actor's row: on its own, a group of one (highlighted); its switch, its group or on its own. */
function ActorRow({ r }: { r: MgActorRow }) {
  const { g, a, lone, around } = r,
    name = H.actorTitle(a);
  const drag = H.isCoordinator(a) ? {} : { draggable: true, onDragStart: (ev: DragEvent) => G.dragActor(ev, g, a) };
  return (
    <div
      className={"mg-row actor" + (lone ? " defines" : "")}
      data-key={r.key}
      style={{ "--depth": r.depth } as CSSProperties}
      title={
        lone
          ? `On its own · shares context with no other actor${around ? "" : ". Drag it into a folder to join that folder's group."}`
          : undefined
      }
      {...drag}
    >
      <Name fold="" name="" has={false} open>
        <Face a={a} />
        <span>{name || a.channel.slice(0, 8)}</span>
      </Name>
      <Switch
        label={`${name}: its group`}
        options={around ? [inOf(around), "On its own"] : ["On its own"]}
        now={lone && around ? 1 : 0}
        ask={() => (lone ? A.askJoin(g) : A.askAloneHere(g, a))}
        why={r.why}
      />
    </div>
  );
}

/** A new folder's name, typed in its row: Enter makes it, Esc (the dialog's) or an empty box leaves it, a click elsewhere
 * makes it as typed -- as the list's own box does. Focused as it opens, its caret at the end. */
function NamingBox({ g, value }: { g: string | null; value: string }) {
  const opened = useCallback((n: HTMLInputElement | null) => {
    if (!n) return;
    n.focus();
    n.setSelectionRange(n.value.length, n.value.length);
  }, []);
  return (
    <input
      ref={opened}
      className="mg-input"
      type="text"
      maxLength={60}
      aria-label="New folder's name"
      placeholder={g === null ? "Folder name (a new group)" : "Folder name"}
      defaultValue={value}
      onInput={(ev) => S.typed(ev.currentTarget.value)}
      onKeyDown={(ev) => {
        if (ev.key !== "Enter") return;
        ev.preventDefault();
        A.endNaming(true);
      }}
      onBlur={(ev) => {
        // left for elsewhere in it (not the window left, nor the box taken away as Manage groups is drawn again)
        if (S.naming() && document.hasFocus() && ev.currentTarget.isConnected) A.endNaming(true);
      }}
    />
  );
}
