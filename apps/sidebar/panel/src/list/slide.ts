// Where each gatherer's actors were put when the list was last drawn: channel -> place, top first.
// So that a row moved by a change (an actor closed into its fold, a folder opened above it) does not jump to its new
// place, each row, group heading and gatherer is keyed (data-key) -- React keeps it the same element from one draw to
// the next (AgentList.tsx) -- its place and status taken before the list is drawn again (listPlaces), and after it
// (slideList) set back where it was and moved to where it is now. An actor whose status changed, and so its group,
// slides over the others; one new to the list fades in; its status dot grows into its new state. Only the rows in view,
// before or after, move so: one out of sight both times is left where it is -- with a long list open (a closed line's
// hundreds), every row animated kept the page's one thread, the panels' too, busy for the whole slide. A row coming
// from far out of sight comes in from just past the frame's edge. None of it for a reader who asks for less motion.

/** A row's place before the list is drawn again: its top, its status (its dot's word), its group. */
export type Places = Map<string, { top: number; status: string | null; group: string | undefined }>;

/** How far past the frame's top and bottom a row still counts as in view (px). */
const NEAR = 48;
const inView = (top: number, height: number): boolean => top + height > -NEAR && top < innerHeight + NEAR;

export function listPlaces(root: HTMLElement): Places {
  const places: Places = new Map();
  for (const n of root.querySelectorAll<HTMLElement>("[data-key]")) {
    const dot = n.querySelector(":scope > .a-main > .dot");
    places.set(n.dataset.key!, {
      top: n.getBoundingClientRect().top,
      status: dot && dot.getAttribute("aria-label"),
      group: n.dataset.group,
    });
  }
  return places;
}

/** What a row does as the list is drawn again: slides from `dy` px off where it is now (0: stays), over the rows it
 * passes (`over`: its group changed; `bg`, the colour it goes over them on), fades in (new), its dot grows (`dot`). */
interface Move {
  n: HTMLElement;
  fade: boolean;
  dy: number;
  over: boolean;
  bg: string | null;
  dot: Element | null;
}

export function slideList(root: HTMLElement, was: Places): void {
  if (!was.size || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const side = getComputedStyle(root).backgroundColor;
  // every place read first, then the rows moved: a style set between two reads would lay the list out again for each
  const moves: Move[] = [];
  for (const n of root.querySelectorAll<HTMLElement>("[data-key]")) {
    const at = n.getBoundingClientRect(),
      seen = inView(at.top, at.height);
    const before = was.get(n.dataset.key!);
    if (!before) {
      if (seen) moves.push({ n, fade: true, dy: 0, over: false, bg: null, dot: null });
      continue;
    }
    const dot = n.querySelector(":scope > .a-main > .dot"),
      changed = seen && !!dot && !!before.status && dot.getAttribute("aria-label") !== before.status;
    const regrouped = changed || (!!before.group && n.dataset.group !== before.group);
    const far = Math.max(innerHeight, at.height + NEAR);
    let dy = before.top - at.top;
    if (Math.abs(dy) < 1 || !(seen || inView(before.top, at.height))) dy = 0;
    else dy = Math.max(-far, Math.min(far, dy)); // (from far out of sight: from just past the edge)
    if (!dy && !changed) continue;
    const bg = dy && regrouped ? getComputedStyle(n).backgroundColor : null;
    moves.push({ n, fade: false, dy, over: !!dy && regrouped, bg, dot: changed ? dot : null });
  }
  for (const { n, fade, dy, over, bg, dot } of moves) {
    if (fade) {
      n.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 250, easing: "ease-out" });
      continue;
    }
    if (dy) {
      const frames: Keyframe[] = [{ transform: `translateY(${dy}px)` }, { transform: "none" }];
      if (over) {
        // past the rows between: over them, on the list's own background if it has none
        n.style.position = "relative";
        n.style.zIndex = "1";
        if (bg === "rgba(0, 0, 0, 0)" || bg === "transparent") {
          frames[0].backgroundColor = side;
          frames[1].backgroundColor = side;
        }
      }
      n.animate(frames, { duration: 380, easing: "cubic-bezier(.2, .8, .2, 1)" }).onfinish = () => {
        n.style.position = n.style.zIndex = "";
      };
    }
    if (dot)
      dot.animate(
        [
          { transform: "scale(.2)", opacity: 0 },
          { transform: "scale(1)", opacity: 1 },
        ],
        {
          duration: 320,
          delay: 120,
          easing: "ease-out",
          fill: "backwards",
        },
      );
  }
}
