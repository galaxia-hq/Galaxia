// THE LIST'S OTHER SHAPES, as the page around them draws them (modes.ts, monitor.ts, card.ts, manage.ts): the top bar's
// counts, the rail, the monitor over the whole page, the hover card, Manage groups, the list's own buttons over the rail
// and in the top bar -- each drawn into its box at once, from its view-model, so what the page does next (its place
// measured, its cards watched) finds it drawn.
import { flushSync } from "react-dom";
import { mountIn, type Mount } from "../../core/ui/mounts";
import { Card, type CardHost, type CardModel } from "./Card";
import type { Totals } from "./groups";
import type { MonitorModel } from "./monitor-model";
import { ListDialogs, type DialogsHost, type DialogsModel } from "./ManageGroups";
import { Monitor, type MonitorHost } from "./Monitor";
import { Rail, type RailHost } from "./Rail";
import type { RailModel } from "./rail-model";
import { TotalsChips, totalsSaid } from "./Totals";
import type { ListButtonsInfo } from "./host";
import { FullButton, ListButtons, type ButtonsHost } from "./ListButtons";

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

/** The monitor drawn into `box`, by now. */
export function drawMonitor(box: HTMLElement, m: MonitorModel, host: MonitorHost): void {
  draw(() => rootOf(box).render(<Monitor m={m} host={host} />));
}

/** The rail drawn into `box`, by now. */
export function drawRail(box: HTMLElement, m: RailModel, host: RailHost): void {
  draw(() => rootOf(box).render(<Rail m={m} host={host} />));
}

/** The hover card's contents drawn into `box` (#actor-card), by now: the page places it next, by its size. */
export function drawCard(box: HTMLElement, m: CardModel, host: CardHost): void {
  draw(() => rootOf(box).render(<Card m={m} host={host} />));
}

/** Manage groups and the question a move asks first, as they are now (none open: none drawn). */
let dialogsBox: HTMLElement | null = null;
export function drawListDialogs(m: DialogsModel, host: DialogsHost): void {
  if (!dialogsBox) {
    dialogsBox = Object.assign(document.createElement("div"), { className: "list-dialogs" });
    document.body.append(dialogsBox);
  }
  const box = dialogsBox;
  draw(() => rootOf(box).render(<ListDialogs m={m} host={host} />));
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
