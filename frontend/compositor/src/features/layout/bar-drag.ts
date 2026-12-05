// WHAT IS DRAGGED OVER THE TABS' BAR (tabs.ts), shown there as it goes. A tab, by its name, along the bar: the others
// slid aside as they would lie were it let go there, its own place dimmed. A task, by its card head (work.ts's carry):
// "New tab" in the bar meanwhile, and where it would go marked -- another tab's name, into that tab; the tab shown's,
// nowhere; anywhere else on the bar, a new tab. What is marked is the bar's store (TabBar.tsx draws it: `show`); the
// slides are set on the tabs drawn, as they go (React draws no tab's transform).
import type { BarState } from "./TabBar";

/** Where a task dragged over the bar would go: a tab (its id), a new tab, or nowhere. */
export type Into = string | "new" | null;

export class BarDrag {
  /** The tab dragged along the bar (its id), if one is. */
  lifted: string | null = null;

  constructor(
    /** the bar's list of tabs, as drawn */
    private readonly list: () => HTMLElement | null,
    /** what the bar shows of a drag, changed */
    private readonly show: (s: Partial<BarState>) => void,
  ) {}

  /** Tab `id` picked up by its name: dimmed, the others sliding, once the browser has its picture to drag. */
  lift(id: string): void {
    this.lifted = id;
    setTimeout(() => {
      if (this.lifted === id) this.show({ lifted: id });
    }, 0);
  }
  /** Where the tab dragged would go, the pointer at `x`: its place among the others -- before the first whose middle is
   * past the pointer, as they lie (offsets: not as they are slid aside meanwhile). */
  slotAt(x: number): number {
    const list = this.list();
    if (!list) return 0;
    const at = x - list.getBoundingClientRect().left,
      others = this.chips().filter((e) => e.dataset.id !== this.lifted),
      i = others.findIndex((e) => e.offsetLeft + e.offsetWidth / 2 > at);
    return i < 0 ? others.length : i;
  }
  /** The tabs slid aside as they would lie with the one dragged at place `slot` among the others: the ones it passes a
   * place toward where it was, it past them -- none, as they lie. Each tab's slide set only where it changes: the drag's
   * events come many times a second, the pointer still or not, and a slide set again (or undone and set, a measure
   * between) starts its tab's move over -- tabs jerking back and forth as they go. */
  slide(slot: number | null): void {
    const chips = this.chips(),
      list = this.list(),
      from = chips.findIndex((e) => e.dataset.id === this.lifted),
      to = new Map<HTMLElement, string>();
    if (list && slot !== null && from >= 0 && slot !== from) {
      // measured first, then set: no measure between two sets (offsets as they lie: a slide doesn't change them)
      const gap = parseFloat(getComputedStyle(list).columnGap) || 0,
        step = (e: HTMLElement): number => e.offsetWidth + gap,
        passed = slot > from ? chips.slice(from + 1, slot + 1) : chips.slice(slot, from),
        way = slot > from ? -1 : 1,
        by = step(chips[from]);
      // (whole pixels: as the browser keeps them, so the one set reads back the same)
      to.set(chips[from], `translateX(${Math.round(-way * passed.reduce((n, e) => n + step(e), 0))}px)`);
      for (const e of passed) to.set(e, `translateX(${Math.round(way * by)}px)`);
    }
    for (const e of chips) {
      const t = to.get(e) ?? "";
      if (e.style.transform !== t) e.style.transform = t;
    }
  }
  /** (29.3) A tab of another window's dragged over the bar: room made for it at place `slot` -- the tabs from there on
   * slid along by a tab's width -- none: back where they lie. */
  gap(slot: number | null): void {
    const chips = this.chips(),
      list = this.list();
    const gap = list ? parseFloat(getComputedStyle(list).columnGap) || 0 : 0;
    const by =
      slot === null || !chips.length ? 0 : Math.round(chips[Math.min(slot, chips.length - 1)].offsetWidth + gap);
    chips.forEach((e, i) => {
      const t = slot !== null && i >= slot && by ? `translateX(${by}px)` : "";
      if (e.style.transform !== t) e.style.transform = t;
    });
  }
  /** The tab dragged let go (dropped, or the drag given up): the others back where they lie. False if none was. */
  drop(): boolean {
    if (!this.lifted) return false;
    this.slide(null);
    this.lifted = null;
    this.show({ lifted: null });
    return true;
  }

  /** A task that can go to another tab picked up, or put down: "New tab" shown in the bar meanwhile. */
  carrying(on: boolean): void {
    this.show(on ? { ghost: true } : { ghost: false, into: null });
  }
  /** Where a task dragged over the bar would go, `current` the tab shown. */
  into(ev: { target: EventTarget | null }, current: string): Into {
    const chip = ev.target instanceof Element ? ev.target.closest<HTMLElement>(".lay-tab[data-id]") : null;
    if (!chip) return "new";
    return chip.dataset.id === current ? null : chip.dataset.id!;
  }
  /** That place marked (none: no mark). */
  mark(to: Into): void {
    this.show({ into: to });
  }

  private chips(): HTMLElement[] {
    return [...(this.list()?.querySelectorAll<HTMLElement>(".lay-tab[data-id]") ?? [])];
  }
}
