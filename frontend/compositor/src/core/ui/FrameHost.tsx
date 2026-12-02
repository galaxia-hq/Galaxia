// THE FRAME HOST (DESIGN.md, step 12's phase 6): every panel's frame, and the element it is drawn in -- an app's panel,
// an agent pane's Chat, a pane beside the page's own, a slot's app, Settings, a popup's page -- made by React, each in
// its place (the element it goes in: the apps' row, the panes' box, a pane, a slot's box, the box of a tab showing
// nothing) through a portal of the page's one root (app/Page.tsx renders <FrameHost />), or, for what goes at the page's
// own level (a popup's page, a drag's label: PAGE), in the root's own box (index.html's #app, laid out as the body's
// own: no portal, nor its listeners, for them), keyed, and kept there, the same element, till its owner lets it go
// (`release`: its pane closed, its panel, its popup's frame). A frame moved in the page loads its page anew, its state
// lost -- and React moves a keyed element only to put its place's elements in another order -- so each place's are kept
// in the order they were made, a new one after the others, one let go taken out: none is ever moved, put elsewhere or
// made again while its owner keeps it (e2e/frames-never-moved.spec.ts). Where each is on the screen is its style's
// alone: place.ts's position, CSS's `order` where the page's stylesheet lays them out (a phone's width).
//
// What an element is, its owner says once, as it is made: React draws it once and never again (the same element at
// each draw), so what its owner changes on it after -- its classes, hidden, its place on the screen -- stays as it set
// it. Made at once (flushSync: its owner reads its nodes next, through its refs), and taken out at once.
import { Fragment, memo, useLayoutEffect, useReducer, type ReactElement, type ReactNode } from "react";
import { createPortal, flushSync } from "react-dom";

/** An element the host keeps in its place, till its owner lets it go: taken out of the page then, at once. */
export interface Held {
  release(): void;
}

interface Entry {
  readonly id: number;
  readonly element: ReactElement;
}
/** The page's own level, as a place: the root's own box (#app, laid out as if it were not there), in the page's body
 * -- for what is drawn over the page by its own position (a popup's page, a drag's label), as the body's own were. */
export const PAGE: Element | null = typeof document === "undefined" ? null : document.getElementById("app");
/** Each place's elements, in the order they were made (a place with none dropped). */
const places = new Map<Element, readonly Entry[]>();
/** Each place's own number, from its first element: the places drawn in that order, whatever was dropped since. */
const placeIds = new WeakMap<Element, number>();
let made = 0;
/** What draws the places, told they changed: the App's <FrameHost />, one in the page (a test's own root may draw them
 * too: the newest draws them, the others none). */
const hosts: (() => void)[] = [];
const changed = (): void => hosts.at(-1)?.();

/** `element` made in `place` (PAGE: at the page's own level), after what is there already, and kept there -> what lets
 * it go. Its refs are given its nodes as it returns. (Made inside React's own draw, a moment later: an owner's mistake,
 * said so.) */
export function hold(place: Element | null, element: ReactElement): Held {
  if (!place) place = document.body; // (a test's page, with no root's box of the page's: the body itself)
  const id = ++made;
  const entry: Entry = { id, element: <Fragment key={id}>{element}</Fragment> }; // (keyed once: the same at each draw)
  if (!placeIds.has(place)) placeIds.set(place, made);
  places.set(place, [...(places.get(place) || []), entry]);
  flushSync(changed);
  let kept = true;
  return {
    release() {
      if (!kept) return;
      kept = false;
      const now = (places.get(place) || []).filter((e) => e !== entry);
      if (now.length) places.set(place, now);
      else places.delete(place);
      flushSync(changed);
    },
  };
}

/** What a ref was given, once the element is made: there, or an error of the page's -- no host drawing (none in the
 * page yet), or made inside React's own draw. */
export function madeNode<T>(node: T | null | undefined, what: string): T {
  if (!node) throw new Error(`the frame host: ${what} not made (no <FrameHost /> drawing, or made inside a draw)`);
  return node;
}

/** How many elements the host keeps now (for tests). */
export const framesHeld = (): number => [...places.values()].reduce((n, list) => n + list.length, 0);

/** One place's elements, each keyed, in the order they were made (each the same element at each draw: not drawn
 * again); in a portal to the place -- but the page's own level's, drawn in the root's own box. */
const Place = memo(function Place({ place, list }: { place: Element; list: readonly Entry[] }) {
  const drawn = list.map((e) => e.element);
  return place === PAGE ? drawn : createPortal(drawn, place);
});

const NONE = new Map<Element, readonly Entry[]>();
/** Every place's elements, each drawn into its place: what the App renders, once. */
export function FrameHost(): ReactNode {
  const [, redraw] = useReducer((n: number) => n + 1, 0);
  const shown = hosts.at(-1) === redraw ? places : NONE;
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
  return [...shown]
    .sort(([a], [b]) => placeIds.get(a)! - placeIds.get(b)!)
    .map(([place, list]) => <Place key={placeIds.get(place)} place={place} list={list} />);
}
