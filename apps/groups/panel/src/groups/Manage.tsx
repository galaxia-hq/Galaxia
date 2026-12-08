// MANAGE GROUPS and the question a merge asks first, as Radix's dialogs (each a <dialog>, .mg-dialog and .mv-dialog):
// focus kept in the one on top while it is open, a press outside closing it, Esc closing the one on top -- Esc while a
// name is typed closes that box, not the panel; while a change is under way, nothing closes. Every Esc Groups takes is
// its own (prevented): what is left of it, none, goes on to the page. Manage groups (model/rows.ts's rows; step 35: the
// groups alone, no tree): each group, its counts, where its folder sits, Rename and "Merge into…"; a new group made at
// its head. The question: the group removed, who joins whom, who rebuilds its context, where its folder goes; Cancel,
// and the button that does it. What each does is ask.ts's.
import * as D from "@radix-ui/react-dialog";
import { StrokeIcon } from "@galaxia/ui/Icon";
import { useCallback, useEffect, useRef, useSyncExternalStore } from "react";
import * as A from "./ask";
import { CTX } from "./ctx";
import { host } from "./host";
import * as H from "./model/home";
import { buildManage, type MgGroupRow, type MgRow } from "./model/rows";
import type { Gatherer } from "./model/types";
import * as S from "./store";

/** The icons Manage groups draws: each a path in a 16x16 box (the page's own, core/page/icons.ts). */
const ICONS = {
  x: "M4.5 4.5l7 7M11.5 4.5l-7 7",
  pencil: "M10.5 2.5l3 3L6 13H3v-3z",
  // a group (the page's own: two side by side), not a folder: where things are filed is the list's
  group:
    "M5.75 3.5a1.75 1.75 0 1 1 0 3.5a1.75 1.75 0 1 1 0-3.5zM10.25 3.5a1.75 1.75 0 1 1 0 3.5a1.75 1.75 0 1 1 0-3.5zM2.5 12.5c0-1.9 1.4-3.25 3.25-3.25S9 10.6 9 12.5M7 12.5c0-1.9 1.4-3.25 3.25-3.25s3.25 1.35 3.25 3.25",
} as const;
const Icon = ({ name, size }: { name: keyof typeof ICONS; size: number }) => <StrokeIcon d={ICONS[name]} size={size} />;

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
  const naming = S.useGroups((s) => s.naming);
  const move = S.useGroups((s) => s.move);
  S.useGroups((s) => s.home); // (drawn again as the home changes)
  useEffect(() => host().onHome(S.homeChanged), []);
  const rows = open ? buildManage(CTX, { naming }) : [];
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

/** Manage groups' panel: its head (a new group; its ×), what it says, then a row for each group. */
function Manage({ rows, naming }: { rows: MgRow[]; naming: S.Naming | null }) {
  const groups = rows.filter((r): r is MgGroupRow => r.kind === "group").map((r) => r.g);
  return (
    <div className="newform mg-form">
      <div className="br-title">
        <D.Title asChild>
          <h3>Manage groups</h3>
        </D.Title>
        <button
          type="button"
          className="mg-new"
          title="A new group, with no actors yet"
          onClick={() => S.startNaming(null, null, null)}
        >
          <Icon name="group" size={14} />
          New group
        </button>
        <button type="button" className="x" aria-label="Close" onClick={() => host().close()}>
          <Icon name="x" size={16} />
        </button>
      </div>
      <div className="mg-top">
        <p className="mg-say">
          Actors share context only within their group. Where something is filed in the list doesn&apos;t change its
          group: use &ldquo;Group…&rdquo; on it there. Here, rename a group or merge it into another.
        </p>
      </div>
      <div className="mg-tree mg-groups" role="list">
        {rows.map((r) =>
          r.kind === "naming" ? (
            <div key={r.key} className="mg-row naming" role="listitem">
              <span className="mg-name">
                <Icon name="group" size={14} />
                <NamingBox key={naming?.n} value={naming?.value || ""} renaming={false} />
              </span>
            </div>
          ) : (
            <GroupRow key={r.key} r={r} naming={naming} groups={groups} />
          ),
        )}
      </div>
    </div>
  );
}

/** A group's row: its name -- its box while renamed -- how many actors and apps it has, where its folder sits, hidden or
 * not; Rename, and "Merge into…" the other groups. */
function GroupRow({ r, naming, groups }: { r: MgGroupRow; naming: S.Naming | null; groups: Gatherer[] }) {
  const others = groups.filter((g) => g !== r.g);
  return (
    <div className="mg-row group" data-key={r.key} role="listitem">
      <span className="mg-name">
        <Icon name="group" size={14} />
        {r.renaming && naming ? <NamingBox key={naming.n} value={naming.value} renaming /> : <b>{r.title}</b>}
        <span className="mg-n">{r.says}</span>
        {r.where ? <span className="mg-where">in {r.where}</span> : null}
        {r.hidden ? <span className="mg-where">hidden in the list</span> : null}
      </span>
      <button
        type="button"
        className="mg-act rename"
        title={`Rename ${r.title}`}
        aria-label={`Rename ${r.title}`}
        onClick={() => S.startRenaming(r.g.name, r.title)}
      >
        <Icon name="pencil" size={13} />
        Rename
      </button>
      <select
        className="mg-merge"
        aria-label={`Merge ${r.title} into another group`}
        title={others.length ? `Merge ${r.title} into another group` : "No other group to merge it into"}
        disabled={!others.length}
        value=""
        onChange={(ev) => {
          const to = others.find((g) => g.name === ev.currentTarget.value);
          if (to) void A.askMergeInto(r.g, to);
        }}
      >
        <option value="">Merge into…</option>
        {others.map((g) => (
          <option key={g.name} value={g.name}>
            {H.titleOf(CTX, g)}
          </option>
        ))}
      </select>
    </div>
  );
}

/** A name typed in its row -- a new group's, or (`renaming`) a group's new title: Enter keeps it, Esc (the dialog's) or
 * an empty box leaves it, a click elsewhere keeps it as typed. Focused as it opens, its caret at the end. */
function NamingBox({ value, renaming }: { value: string; renaming: boolean }) {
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
      aria-label={renaming ? "The group's name" : "New group's name"}
      placeholder="Group name"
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
