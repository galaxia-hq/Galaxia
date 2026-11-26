// The card's own page (card.ts): Chat's popup "lines", this app's page again in a frame the page places above a
// minimized pane's lines. It has no connection of its own: what it draws comes from the panel that opened it, over
// their port (CardWire), and what the reader does in it goes back that way (CardSaid) -- the turn opened, an earlier
// turn's commands asked for, the chat shown again at a turn.
import { flushSync } from "react-dom";
import { createElement } from "react";
import type { Root } from "react-dom/client";
import type { GalaxiaPopupSelf } from "@galaxia/kit/galaxia";
import type { Command } from "../types";
import { CardBody, type CardData } from "./CardBody";
import type { CardSaid, CardWire } from "./card";

/** The card drawn in `node` from what the panel handed it, each time it does; what the reader does handed back. */
export function startPopup(popup: GalaxiaPopupSelf, root: Root, node: HTMLElement): void {
  const say = (m: CardSaid) => popup.post(m);
  // where its body is kept scrolled as the card is sized -- the page sizes its frame to the card after it is drawn,
  // and again as it grows: at its end, or at the user's last message -- till the reader scrolls it
  let place: (() => void) | null = null;
  const sized = new ResizeObserver(() => place?.());
  for (const t of ["wheel", "pointerdown", "keydown", "touchstart"]) node.addEventListener(t, () => (place = null));
  popup.onMessage((m) => {
    const w = m as CardWire;
    const old = node.querySelector<HTMLElement>(".mh-body");
    const atEnd = !old || old.scrollHeight - old.scrollTop - old.clientHeight < 8,
      top = old ? old.scrollTop : 0;
    const d: CardData = {
      ...w,
      opened: new Set(w.opened),
      fetched: new Map<string, readonly Command[] | Promise<unknown>>(
        w.fetched.map(([k, v]) => [k, v === null ? new Promise(() => {}) : v]),
      ),
      toggle: (key, on) => say({ toggle: key, on }),
      fetchTurn: (t) => say({ fetchTurn: t }),
      openAt: (n, side) => say({ openAt: n, side }),
    };
    flushSync(() => root.render(createElement(CardBody, { d })));
    if (w.ink) node.style.setProperty("--mh-ink", w.ink);
    else node.style.removeProperty("--mh-ink");
    if (w.fresh) {
      node.classList.remove("grow");
      void node.offsetWidth;
      node.classList.add("grow");
    }
    const body = node.querySelector<HTMLElement>(".mh-body");
    if (!body) return;
    const toEnd = () => {
      body.scrollTop = body.scrollHeight;
    };
    if (w.fresh) {
      // at its end; from the user's line, at their last message
      const you = w.kind === "you" ? [...body.querySelectorAll<HTMLElement>(".mh-you")].pop() : undefined;
      place = you
        ? () => {
            body.scrollTop = you.offsetTop - 8;
          }
        : toEnd;
    } else if (atEnd) place ??= toEnd;
    else body.scrollTop = top;
    place?.();
    sized.disconnect();
    sized.observe(body);
    sized.observe(node);
  });
}
