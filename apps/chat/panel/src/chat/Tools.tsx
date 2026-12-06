// The bar on top of the Chat view's conversation: what each turn shows -- the agent's messages, its thoughts, its
// commands (and which kinds of them, in a list opened by the caret beside), the messages to and from other agents, the
// notices of apps and watches -- each a box ticked or not (shown.ts); and every turn folded or shown whole at once
// ("Collapse all", "Expand all": store.ts). With a panel open above the panes, the pane's head too, at its other end, as
// small icons (PaneActs.tsx): the head itself hidden, its room the chat's.
// Hidden till the pointer comes to it (or a key to one of its switches): on its own, laid over the conversation's top
// from a thin strip there (.fl-tools-at), the conversation not moved; with the pane's head, its row kept for the head's
// icons, the switches in it shown on the row's hover.
// The switches on one line, never two: where they don't fit (the room left beside the head's icons, a narrow pane),
// folded into one button, "Show" and the marks of those on, that opens them as a list (ShownMenu; the CSS picks which
// shows, by the room the switches have: container "shown").
import { Fragment, useEffect, useRef, useState, type ReactNode } from "react";
import { StrokeIcon } from "@galaxia/ui/Icon";
import { CMD_KINDS, SHOWN, useShown, type CmdKind, type Shown } from "./shown";
import { foldsOf } from "./store";

/** Two chevrons turned in, or out: every turn folded, or shown whole. */
const COLLAPSE = "M4.5 2.75 8 6.25l3.5-3.5M4.5 13.25 8 9.75l3.5 3.5",
  EXPAND = "M4.5 6.25 8 2.75l3.5 3.5M4.5 9.75 8 13.25l3.5-3.5",
  CARET = "M4.5 6.25 8 9.75l3.5-3.5";
/** Each switch's mark: a speech bubble, a thought's cloud, a terminal, other agents, a notice's bell. */
const MARKS: Record<Shown, string> = {
  messages:
    "M2.5 4a1.5 1.5 0 0 1 1.5-1.5h8A1.5 1.5 0 0 1 13.5 4v5.5A1.5 1.5 0 0 1 12 11H7l-3 2.5V11a1.5 1.5 0 0 1-1.5-1.5z",
  thoughts: "M5 10.5a3 3 0 1 1 1-5.8 3.2 3.2 0 0 1 6 1.3 2.3 2.3 0 0 1-.5 4.5zM4.25 13.25h.01M2.75 12h.01",
  commands:
    "M3.25 2.75h9.5a1.5 1.5 0 0 1 1.5 1.5v7.5a1.5 1.5 0 0 1-1.5 1.5h-9.5a1.5 1.5 0 0 1-1.5-1.5v-7.5a1.5 1.5 0 0 1 1.5-1.5zM4.5 6.25l2 1.75-2 1.75M8.25 10.25h3.25",
  agents:
    "M5.5 3a2 2 0 1 1 0 4a2 2 0 1 1 0-4zM1.75 13c.3-2.2 1.8-3.5 3.75-3.5s3.45 1.3 3.75 3.5M11 4a1.6 1.6 0 1 1 0 3.2a1.6 1.6 0 1 1 0-3.2zM10.5 9.6c1.9-.3 3.4.9 3.75 3.15",
  notices: "M4.25 11V7.5a3.75 3.75 0 0 1 7.5 0V11l1 1.25h-9.5zM6.75 13.75h2.5",
};

export function Tools({ actor, acts }: { actor: string; acts: ReactNode }) {
  const { on, set, hiddenCmds, setCmd } = useShown();
  const folds = () => foldsOf(actor).getState();
  const some = hiddenCmds.size > 0; // the commands shown but some kinds of them left out
  const bar = (
    <div className={"fl-tools" + (acts ? " head" : "")} role="toolbar" aria-label="What the conversation shows">
      <span className="fl-shown-at">
        <span className="fl-shown" role="group" aria-label="Show">
          <span className="lbl">Show</span>
          {SHOWN.map(([k, words, what]) => (
            <span key={k} className="fl-show-at" data-shown={k}>
              <label className="fl-show" title={`${on[k] ? "Hide" : "Show"} ${what}`}>
                <Box checked={on[k]} partly={k === "commands" && on[k] && some} onChange={(v) => set(k, v)} />
                <StrokeIcon d={MARKS[k]} size={13} />
                <span className="w">{words}</span>
              </label>
              {k === "commands" ? <Kinds hidden={hiddenCmds} setCmd={setCmd} /> : null}
            </span>
          ))}
        </span>
        <ShownMenu />
      </span>
      <span className="fl-alls">
        <button
          type="button"
          className="fl-all"
          data-all="collapsed"
          title="Collapse all: every earlier turn folded to your message"
          aria-label="Collapse all"
          onClick={() => folds().collapseAll()}
        >
          <StrokeIcon d={COLLAPSE} size={14} />
          <span className="w">Collapse all</span>
        </button>
        <span className="sep" aria-hidden="true">
          ·
        </span>
        <button
          type="button"
          className="fl-all"
          data-all="expanded"
          title="Expand all: every turn shown whole, with all its messages"
          aria-label="Expand all"
          onClick={() => folds().expandAll()}
        >
          <StrokeIcon d={EXPAND} size={14} />
          <span className="w">Expand all</span>
        </button>
      </span>
      {acts}
    </div>
  );
  return acts ? bar : <div className="fl-tools-at">{bar}</div>;
}

/** A switch's box: ticked or not; `partly`, its kinds not all shown (the box's mixed state). */
function Box({ checked, partly, onChange }: { checked: boolean; partly: boolean; onChange: (v: boolean) => void }) {
  const box = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (box.current) box.current.indeterminate = partly;
  }, [partly]);
  return <input ref={box} type="checkbox" checked={checked} onChange={(ev) => onChange(ev.currentTarget.checked)} />;
}

/** A list opened by a button: open or not, closed by a press outside `at` or Esc. */
function usePopup() {
  const [open, setOpen] = useState(false);
  const at = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (ev: PointerEvent) => {
      if (!at.current?.contains(ev.target as Node)) setOpen(false);
    };
    const esc = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", away, true);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("pointerdown", away, true);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  return { open, setOpen, at };
}

/** The kinds of command, each a box ticked or not; `off`, the commands not shown (the boxes kept, not to be changed). */
function KindBoxes({
  hidden,
  setCmd,
  off = false,
}: {
  hidden: ReadonlySet<string>;
  setCmd: (k: CmdKind, on: boolean) => void;
  off?: boolean;
}) {
  return CMD_KINDS.map(([k, words]) => (
    <label key={k} className="fl-kind" data-kind={k}>
      <input
        type="checkbox"
        checked={!hidden.has(k)}
        disabled={off}
        onChange={(ev) => setCmd(k, ev.currentTarget.checked)}
      />
      {words}
    </label>
  ));
}

/** The caret beside Commands: a list of the kinds of command, each ticked or not -- closed by a click elsewhere or Esc. */
function Kinds({ hidden, setCmd }: { hidden: ReadonlySet<string>; setCmd: (k: CmdKind, on: boolean) => void }) {
  const { open, setOpen, at } = usePopup();
  const shown = CMD_KINDS.length - hidden.size;
  return (
    <span className="fl-kinds-at" ref={at}>
      <button
        type="button"
        className="fl-caret"
        aria-expanded={open ? "true" : "false"}
        aria-haspopup="true"
        title={`Which commands: ${shown === CMD_KINDS.length ? "every kind" : `${shown} of ${CMD_KINDS.length} kinds`}`}
        aria-label="Which kinds of command"
        onClick={() => setOpen(!open)}
      >
        <StrokeIcon d={CARET} size={12} />
      </button>
      {open ? (
        <span className="fl-pop fl-kinds-pop" role="group" aria-label="Kinds of command">
          <KindBoxes hidden={hidden} setCmd={setCmd} />
        </span>
      ) : null}
    </span>
  );
}

/** The switches folded, where they don't fit on one line: a button, "Show" and the marks of those on, opening them as a
 * list -- Commands' kinds under it, set apart. */
function ShownMenu() {
  const { on, set, hiddenCmds, setCmd } = useShown();
  const { open, setOpen, at } = usePopup();
  const now = SHOWN.filter(([k]) => on[k]);
  return (
    <span className="fl-shown-menu" ref={at}>
      <button
        type="button"
        className="fl-shown-btn"
        aria-expanded={open ? "true" : "false"}
        aria-haspopup="true"
        title={`Showing ${now.map(([, words]) => words.toLowerCase()).join(", ") || "your messages only"}`}
        aria-label="Show"
        onClick={() => setOpen(!open)}
      >
        <span className="lbl">Show</span>
        {now.map(([k]) => (
          <span key={k} className="m" data-mark={k}>
            <StrokeIcon d={MARKS[k]} size={13} />
          </span>
        ))}
        <StrokeIcon d={CARET} size={12} />
      </button>
      {open ? (
        <span className="fl-pop fl-shown-pop" role="group" aria-label="What the conversation shows">
          {SHOWN.map(([k, words, what]) => (
            <Fragment key={k}>
              <label className="fl-kind fl-show-item" data-mark={k} title={`${on[k] ? "Hide" : "Show"} ${what}`}>
                <Box
                  checked={on[k]}
                  partly={k === "commands" && on[k] && hiddenCmds.size > 0}
                  onChange={(v) => set(k, v)}
                />
                <StrokeIcon d={MARKS[k]} size={13} />
                {words}
              </label>
              {k === "commands" ? (
                <span className="fl-show-kinds" role="group" aria-label="Kinds of command">
                  <KindBoxes hidden={hiddenCmds} setCmd={setCmd} off={!on.commands} />
                </span>
              ) : null}
            </Fragment>
          ))}
        </span>
      ) : null}
    </span>
  );
}
