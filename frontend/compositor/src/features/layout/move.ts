// A panel MOVED by dragging its head: while it is dragged, the work area covered -- so the frames under the pointer take
// none of the drag, and a Browser's native page is pictured in its place (apps/native.ts) -- the panel dragged marked,
// and, over another panel of its task, where it would go: a side of it (the two then side by side, or one over the
// other) or all of it (the two swapped). Dropped there, it goes there. The drag is the browser's own (drag and drop), so
// it goes on over the apps' frames; whatever starts it ends it.
import { createElement as h, type DragEvent as ReactDragEvent, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { zoneAt, zoneRect, type Zone } from "./arrange";
import type { Rect } from "../../core/model/tree";
import { mountIn, type Mount } from "../../core/ui/mounts";

export interface MoveHooks {
  /** Where each panel is, by its id (the work area's own coordinates). */
  rects: () => Map<string, Rect>;
  /** The panels `id` can go beside: its task's others shown. */
  targets: (id: string) => string[];
  /** How near a side of `target` the drop goes on that side (arrange.ts's zoneAt): a half, always on a side; none, in
   * its place (another tab's name: the panel into that tab). */
  edge?: (id: string, target: string) => number;
  /** Dropped (`copy`: ⌥ held). */
  moved: (id: string, target: string, zone: Zone, copy: boolean) => void;
}

const px = (n: number): string => `${n}px`;
function at(e: HTMLElement, r: Rect): void {
  e.style.left = px(r.x);
  e.style.top = px(r.y);
  e.style.width = px(r.w);
  e.style.height = px(r.h);
}

/** What the cover does with the drag over it, and where its mark of the drop goes. */
interface CoverActs {
  to: (e: HTMLElement | null) => void;
  over: (ev: DragEvent) => void;
  leave: (ev: DragEvent) => void;
  drop: (ev: DragEvent) => void;
}
/** A move's cover (React's: a mount of the page's root at the work area's end), over the work area while a panel is
 * dragged: where the panel dragged is (`from`), and where it would go (its `to`, set as the drag goes over: Mover's). */
function Cover({ from, acts }: { from: Rect | null; acts: CoverActs }): ReactNode {
  const native = (fn: (ev: DragEvent) => void) => (ev: ReactDragEvent) => fn(ev.nativeEvent);
  return h(
    "div",
    {
      className: "lay-cover",
      onDragOver: native(acts.over),
      onDragLeave: native(acts.leave),
      onDrop: native(acts.drop),
    },
    h("div", {
      className: "lay-from",
      style: from ? { left: px(from.x), top: px(from.y), width: px(from.w), height: px(from.h) } : undefined,
    }),
    h("div", { className: "lay-to", hidden: true, ref: acts.to }),
  );
}

export class Mover {
  private id = "";
  private cover = false;
  private readonly mount: Mount;
  private to: HTMLElement | null = null;
  private readonly acts: CoverActs = {
    to: (e) => void (this.to = e),
    over: (ev) => {
      const o = this.over(ev),
        to = this.to;
      if (to) to.hidden = !o;
      if (!o) {
        if (ev.dataTransfer) ev.dataTransfer.dropEffect = "none";
        return;
      }
      ev.preventDefault();
      if (ev.dataTransfer) ev.dataTransfer.dropEffect = "move";
      if (to) {
        at(to, o.rect);
        to.dataset.zone = o.zone;
      }
    },
    leave: (ev) => {
      const cover = this.to?.parentElement;
      if (this.to && !cover?.contains(ev.relatedTarget as globalThis.Node | null)) this.to.hidden = true;
    },
    drop: (ev) => {
      ev.preventDefault();
      const o = this.over(ev),
        id = this.id;
      this.end();
      if (o) this.hooks.moved(id, o.target, o.zone, ev.altKey);
    },
  };

  constructor(
    private readonly work: HTMLElement,
    private readonly hooks: MoveHooks,
  ) {
    this.mount = mountIn(work);
    // The drag over the work area before its cover is up -- the cover's timer run after other work the page had waiting,
    // a list measuring what it just drew: up now, so the drag's next events reach it. A browser sends a drag's events
    // only as it moves over a new element, or every few frames while it stays: a drag moved on before the cover came,
    // and stopped, would have none over the cover to show where it goes, nor a drop.
    for (const type of ["dragenter", "dragover"])
      work.addEventListener(
        type,
        () => {
          if (this.id && !this.cover) this.show();
        },
        true,
      );
  }

  /** The panel `id` picked up: false if it has nowhere to go. */
  start(id: string): boolean {
    if (!this.hooks.targets(id).length) return false;
    this.end();
    this.id = id;
    setTimeout(() => this.show(), 0); // not as the drag starts: a page changed under a drag then can end it
    return true;
  }

  /** What is being dragged (its id), if anything. */
  held(): string {
    return this.id;
  }

  end(): void {
    this.id = "";
    if (!this.cover) return;
    this.cover = false;
    flushSync(() => this.mount.render(null));
  }

  // where the drop at the pointer would go: a panel of its task, and which part of it
  private over(ev: DragEvent): { target: string; zone: Zone; rect: Rect } | null {
    const box = this.work.getBoundingClientRect(),
      x = ev.clientX - box.left,
      y = ev.clientY - box.top,
      rects = this.hooks.rects();
    for (const target of this.hooks.targets(this.id)) {
      const r = rects.get(target);
      if (r && x >= r.x && x < r.x + r.w && y >= r.y && y < r.y + r.h) {
        const zone = zoneAt(r, x, y, this.hooks.edge ? this.hooks.edge(this.id, target) : 0.25);
        return { target, zone, rect: zoneRect(r, zone) };
      }
    }
    return null;
  }

  // the cover up, at the work area's end, the panel dragged marked
  private show(): void {
    if (!this.id || this.cover) return;
    this.cover = true;
    const from = this.hooks.rects().get(this.id) || null;
    flushSync(() => this.mount.render(h(Cover, { from, acts: this.acts })));
  }
}
