// (29.5) AN APP'S PANEL SEEN ONCE IT IS DRAWN (DESIGN.md, step 29.5): its frame laid out as ever -- its page laid out to
// its real size meanwhile -- but not seen (apps.css's .app-pane.drawing), till its panel says its page is drawn as the
// page's theme says (`_drawn`: its kit's, two frames after it connected), PANEL_DRAWN_WAIT at most (an app that never
// connects, a kit before 29.5's): so none of an app's page is seen in its own colours, or half drawn, first. A window
// of its own waits on the panels it shows before it is shown (`drawnInSight`: features/layout/windows.ts).
import { SNAPSHOT } from "../../core/page/state";
import { openPanes } from "./drag";

/** ms a panel's frame is kept out of sight at most, its panel not saying it is drawn: shown then anyway */
export const PANEL_DRAWN_WAIT = 1500;

/** A panel's frame kept out of sight till it is drawn. */
export interface Drawing {
  /** once it is drawn (or PANEL_DRAWN_WAIT has passed): its frame seen from then on */
  readonly drawn: Promise<void>;
  /** its panel says it is drawn (the answer to its `_drawn`: none) */
  now(): null;
}

/** Panel `node`'s frame out of sight from now till it is drawn, PANEL_DRAWN_WAIT at most -- in a snapshot, whose panels'
 * kit is its fake (the kit's snapshot.ts), never. */
export function drawing(node: HTMLElement): Drawing {
  if (SNAPSHOT) return { drawn: Promise.resolve(), now: () => null };
  let done = () => {};
  node.classList.add("drawing");
  const said = new Promise<void>((resolve) => (done = resolve));
  const late = setTimeout(() => done(), PANEL_DRAWN_WAIT);
  const drawn = said.then(() => {
    clearTimeout(late);
    node.classList.remove("drawing");
  });
  return {
    drawn,
    now: () => {
      done();
      return null;
    },
  };
}

/** Whether `n` is seen: laid out, and not hidden (the corner's place while it has nothing to show) -- a browser without
 * checkVisibility: laid out. */
const seen = (n: HTMLElement): boolean => {
  const check = (n as { checkVisibility?: (o: { visibilityProperty: boolean }) => boolean }).checkVisibility;
  return check ? check.call(n, { visibilityProperty: true }) : n.getClientRects().length > 0;
};
/** The panels in sight now, each once it is drawn. */
export function drawnInSight(): Promise<void>[] {
  return [...openPanes].filter((p) => p.node.isConnected && seen(p.node)).map((p) => p.drawing.drawn);
}
