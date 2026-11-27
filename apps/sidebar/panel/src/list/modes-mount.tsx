// THE LIST'S OTHER SHAPES, as the page around them draws them (modes.ts, card.ts): the top bar's counts, the rail, the
// hover card, the list's own buttons over the rail and in the top bar (the Monitor's, every actor full screen:
// apps/monitor; Manage groups Groups', apps/groups) -- each drawn into its box at once, from its view-model, so what the
// page does next (its place measured) finds it drawn.
//
// The rail and the card are chunks of their own (their modules, and what they alone import), loaded once the list is
// first drawn (main.tsx), or at once where the panel starts folded (the rail its first draw) -- not with the panel's
// script, which the first draw waits on: drawn once loaded (railReady, cardReady; their callers draw again then).
import { flushSync } from "react-dom";
import { mountIn, type Mount } from "../page/mounts";
import type { CardHost, CardModel } from "./Card";
import type { Totals } from "./groups";
import type { RailHost } from "./Rail";
import type { RailModel } from "./rail-model";
import { TotalsChips, totalsSaid } from "./Totals";
import type { ListButtonsInfo } from "./host";
import { FullButton, ListButtons, type ButtonsHost } from "./ListButtons";

let railMod: typeof import("./Rail") | null = null,
  cardMod: typeof import("./Card") | null = null;
let railLoading: Promise<unknown> | null = null,
  cardLoading: Promise<unknown> | null = null;
/** The rail's chunk, loaded (once). */
export const loadRail = (): Promise<unknown> => (railLoading ??= import("./Rail").then((m) => (railMod = m)));
/** The card's chunk, loaded (once). */
export const loadCard = (): Promise<unknown> => (cardLoading ??= import("./Card").then((m) => (cardMod = m)));
export const railReady = (): boolean => !!railMod;
export const cardReady = (): boolean => !!cardMod;

const roots = new Map<HTMLElement, Mount>();
let drawing = 0;
/** `render` drawn at once -- and, meanwhile, drawingNow(): a box of a view that this draw takes away (its card is
 * another's now, its folder folded) fires its blur as it goes, which is not the reader leaving it. */
function draw(render: () => void): void {
  drawing++;
  try {
    flushSync(render);
  } finally {
    drawing--;
  }
}
export const drawingNow = (): boolean => drawing > 0;
function rootOf(box: HTMLElement): Mount {
  let r = roots.get(box);
  if (!r) {
    box.replaceChildren();
    r = mountIn(box);
    roots.set(box, r);
  }
  return r;
}

/** The top bar's counts drawn into `box`, its title naming every count. */
export function drawTotals(box: HTMLElement, t: Totals): void {
  draw(() => rootOf(box).render(<TotalsChips t={t} />));
  const said = totalsSaid(t).map(([k, , what]) => `${k} ${what}`);
  if (said.length) {
    box.title = said.join(" · ");
    box.setAttribute("aria-label", `Every group's actors: ${said.join(", ")}`);
  } else {
    box.removeAttribute("title");
    box.removeAttribute("aria-label");
  }
}

/** The rail drawn into `box`, by now (its chunk loaded: railReady). */
export function drawRail(box: HTMLElement, m: RailModel, host: RailHost): void {
  const { Rail } = railMod!;
  draw(() => rootOf(box).render(<Rail m={m} host={host} />));
}

/** The hover card's contents drawn into `box` (#actor-card), by now (its chunk loaded: cardReady): the page places it
 * next, by its size. */
export function drawCard(box: HTMLElement, m: CardModel, host: CardHost): void {
  const { Card } = cardMod!;
  draw(() => rootOf(box).render(<Card m={m} host={host} />));
}

/** The list's own buttons drawn into `box` (over the rail), as its shape is now. */
export function drawListButtons(box: HTMLElement, info: ListButtonsInfo, host: ButtonsHost): void {
  draw(() => rootOf(box).render(<ListButtons info={info} host={host} />));
}
/** Every actor over the whole page, or back: its button drawn into `box` (the top bar's). */
export function drawFullButton(box: HTMLElement, full: boolean, set: (full: boolean) => void): void {
  draw(() => rootOf(box).render(<FullButton full={full} set={set} />));
}

/** What is drawn in `box` gone: left, nothing of it kept but what the page read. */
export function forget(box: HTMLElement): void {
  roots.get(box)?.unmount();
  roots.delete(box);
  box.replaceChildren();
}
