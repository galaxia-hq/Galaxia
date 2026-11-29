// EACH TASK'S CARD (work.ts): a frame round its block's panels (its strip with them), where they were placed -- drawn
// over them, letting the pointer by; none at a phone's width, where nothing is placed. A block's box (withBlocks): its
// card's, its panels' all told.
import { createElement, type ReactNode } from "react";
import { flushSync } from "react-dom";
import type { Rect } from "../../core/model/tree";
import { mountIn, type Mount } from "../../core/ui/mounts";

/** Each block's frame (React's: a mount of the page's root in the cards' box), by its block -- where each is set on it
 * as the work area is placed (Cards.draw): a bar dragged moves them at each of its moves, and React draws them only as
 * the blocks framed change. */
function Frames({ blocks }: { blocks: string[] }): ReactNode {
  return blocks.map((b) =>
    createElement("div", { key: b, className: "lay-card", "aria-hidden": "true", "data-block": b }),
  );
}

export class Cards {
  private readonly mount: Mount;
  private drawn = "";

  /** `el`: what the frames are drawn in (the work area's .lay-cards). */
  constructor(readonly el: HTMLElement) {
    this.mount = mountIn(el);
  }

  /** Each of `blocks` framed where `rect` says it is (none: not framed); any other block's frame gone. */
  draw(blocks: string[], rect: (block: string) => Rect | undefined): void {
    const framed = blocks.flatMap((b): [string, Rect][] => {
      const r = rect(b);
      return r ? [[b, r]] : [];
    });
    const sig = JSON.stringify(framed.map(([b]) => b));
    if (sig !== this.drawn) {
      this.drawn = sig;
      const shown = framed.map(([b]) => b);
      flushSync(() => this.mount.render(createElement(Frames, { blocks: shown })));
    }
    const at = new Map(framed);
    for (const e of this.el.querySelectorAll<HTMLElement>(":scope > .lay-card")) {
      const r = at.get(e.dataset.block!);
      if (!r) continue;
      const s = e.style;
      [s.left, s.top, s.width, s.height] = [r.x, r.y, r.w, r.h].map((n) => `${n}px`);
    }
  }
}

/** `rects` (each panel's, by its id) and each block's too, all its panels' (`block`: a panel's block's id; none, of none). */
export function withBlocks(rects: Map<string, Rect>, block: (id: string) => string | undefined): Map<string, Rect> {
  const out = new Map(rects);
  for (const [id, r] of rects) {
    const b = block(id);
    if (b === undefined) continue;
    const was = out.get(b);
    if (!was) out.set(b, { ...r });
    else {
      const x = Math.min(was.x, r.x),
        y = Math.min(was.y, r.y);
      out.set(b, { x, y, w: Math.max(was.x + was.w, r.x + r.w) - x, h: Math.max(was.y + was.h, r.y + r.h) - y });
    }
  }
  return out;
}

/** A part of the work area of class `cls` -- its well, its strips' box, its cards' box, its box for a tab showing
 * nothing -- as the page's build drew it (app/Chrome.tsx); in a test's bare work area, made here, first or last. */
export function workPart(work: HTMLElement, cls: string, first = false): HTMLElement {
  let e = work.querySelector<HTMLElement>(`:scope > .${cls}`);
  if (!e) {
    e = document.createElement("div");
    e.className = cls;
    if (first) work.prepend(e);
    else work.append(e);
  }
  return e;
}
