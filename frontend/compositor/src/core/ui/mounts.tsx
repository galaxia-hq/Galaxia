// What the page's React draws into nodes that its hand-built code makes or places: each a portal of the page's one
// React root (app/App.tsx renders <Mounts />), kept here as state -- the node, and what is drawn in it now -- so the
// App renders it while it is open and drops it once it is closed. A feature asks for one as it used to ask React for a
// root of its own: `mountIn(node)`, then `render(element)` (inside flushSync: drawn at once, as the page draws) and
// `unmount()`. Each mount drawn in a slot of its own, so drawing one does not draw the others again; and in a guard of
// its own, so one that fails empties its node, as a root of its own did, and not the page.
//
// A node handed to hand-built code may be dropped by it without a word (a pane closed, a node made again at each draw):
// such mounts say how many of their kind are kept drawn while off the page (`offPage`), the ones drawn last; the others
// are let go of a moment later, and drawn afresh should their node be drawn again.
import { Component, useLayoutEffect, useReducer, type ReactNode } from "react";
import { createPortal, flushSync } from "react-dom";

/** What a feature draws into its node: as a React root of its own was. */
export interface Mount {
  /** `element` drawn in the node: at once inside flushSync, else on React's next draw */
  render(element: ReactNode): void;
  /** what it drew taken out of the node, at once */
  unmount(): void;
}

/** A mount whose node hand-built code may drop: its kind, and how many of that kind are kept drawn off the page. */
export interface OffPage {
  kind: string;
  offPage: number;
}

interface Slot {
  readonly id: number;
  readonly node: Element;
  element: ReactNode;
  /** when it was drawn last (a count), the newest kept off the page */
  drawnAt: number;
  readonly keep: OffPage | null;
  /** let go of: its mount drawn again makes a new slot */
  gone: () => void;
}

let slots: readonly Slot[] = [];
let made = 0;
let draws = 0;
/** What draws the mounts, told the slots changed: the App's <Mounts />, one in the page (a test's own root may draw
 * them too: the newest draws them); and each slot's own view, told its element changed. */
const hosts: (() => void)[] = [];
const redraws = new Map<number, () => void>();
const NONE: readonly Slot[] = [];

const changed = (): void => hosts.at(-1)?.();
const drop = (slot: Slot): void => {
  slots = slots.filter((s) => s !== slot);
  slot.gone();
};

// The mounts of a kind off the page, but the newest `offPage` of them, let go of -- a moment after a draw, once the
// code that made a node has put it where it goes.
let sweepDue = 0;
function sweepLater(): void {
  if (sweepDue) return;
  sweepDue = window.setTimeout(() => {
    sweepDue = 0;
    const off = new Map<string, Slot[]>();
    for (const s of slots)
      if (s.keep && !s.node.isConnected) off.set(s.keep.kind, [...(off.get(s.keep.kind) || []), s]);
    const gone = [...off.values()].flatMap((list) =>
      list.sort((a, b) => b.drawnAt - a.drawnAt).slice(list[0].keep!.offPage),
    );
    if (!gone.length) return;
    for (const s of gone) drop(s);
    flushSync(changed);
  }, 0);
}

/** A mount drawing into `node` (`keep`: one hand-built code may drop, kept drawn off the page while among the newest of
 * its kind). */
export function mountIn(node: Element, keep: OffPage | null = null): Mount {
  let slot: Slot | null = null;
  return {
    render(element) {
      if (slot) {
        slot.element = element;
        slot.drawnAt = ++draws;
        redraws.get(slot.id)?.();
      } else {
        const s: Slot = {
          id: ++made,
          node,
          element,
          drawnAt: ++draws,
          keep,
          gone: () => {
            if (slot === s) slot = null;
          },
        };
        slot = s;
        slots = [...slots, s];
        changed();
      }
      if (keep) sweepLater();
    },
    unmount() {
      if (!slot) return;
      drop(slot);
      flushSync(changed);
    },
  };
}

/** How many mounts are drawn now (for tests). */
export const mountsOpen = (): number => slots.length;

/** A mount's element, kept from failing the page: one that throws draws nothing -- as a root of its own was emptied --
 * and is reported as an uncaught error was; drawn again once its mount draws something new. */
export class Guard extends Component<{ element: ReactNode }, { failed: boolean; element: ReactNode }> {
  state = { failed: false, element: this.props.element };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  static getDerivedStateFromProps(props: { element: ReactNode }, state: { failed: boolean; element: ReactNode }) {
    return props.element === state.element ? null : { failed: false, element: props.element };
  }
  componentDidCatch(error: unknown) {
    if (typeof reportError === "function") reportError(error);
  }
  render() {
    return this.state.failed ? null : this.props.element;
  }
}

function SlotView({ slot }: { slot: Slot }) {
  const [, redraw] = useReducer((n: number) => n + 1, 0);
  const element = slot.element;
  useLayoutEffect(() => {
    redraws.set(slot.id, redraw);
    if (slot.element !== element) redraw(); // drawn again between its draw and now
    return () => {
      if (redraws.get(slot.id) === redraw) redraws.delete(slot.id);
    };
  });
  return createPortal(<Guard element={element} />, slot.node);
}

/** Every mount open, each drawn into its node: what the App renders, once. */
export function Mounts(): ReactNode {
  const [, redraw] = useReducer((n: number) => n + 1, 0);
  const shown = hosts.at(-1) === redraw ? slots : NONE;
  useLayoutEffect(() => {
    const before = hosts.at(-1);
    hosts.push(redraw);
    before?.(); // (drawing none now)
    redraw();
    return () => {
      hosts.splice(hosts.indexOf(redraw), 1);
      hosts.at(-1)?.();
    };
  }, []);
  useLayoutEffect(() => {
    if (hosts.at(-1) === redraw && slots !== shown) redraw(); // opened or closed between its draw and now
  });
  return shown.map((s) => <SlotView key={s.id} slot={s} />);
}
