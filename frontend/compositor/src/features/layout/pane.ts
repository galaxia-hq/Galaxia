// An actor's pane: its head -- whose it is, its view's controls, its × -- and its main view under it. The page's own pane
// is index.html's (#pane-here: its parts by id, which the page's tests and the reader's own views know it by); each pane
// beside it is made here, the same by class, in the same page (application_layer/server/DESIGN.md, A6), by the frame
// host (core/ui/FrameHost.tsx): in the panes' box, kept there while it is open, its Chat's frame made in it
// (chat-frames.ts). What each shows is Chat's to draw (features/layout/main-view.ts's renderPane), for the actor and view
// the pane is given.
import { createElement as h } from "react";
import { hold, madeNode, type Held } from "../../core/ui/FrameHost";

/** A pane's parts, as the page draws into them. */
export interface PaneParts {
  node: HTMLElement;
  /** its top: the head, in the page's top row (as tall as the tallest head) */
  top: HTMLElement;
  head: HTMLElement;
  /** whose it is: its actor's face and name */
  who: HTMLElement;
  /** its view's controls (features/chat/Controls.tsx) */
  controls: HTMLElement;
  close: HTMLButtonElement;
  /** its view */
  main: HTMLElement;
}

const X =
  '<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"><path d="M4.5 4.5l7 7M11.5 4.5l-7 7"/></svg>';

/** The page's own pane's parts (index.html's). */
export function herePane(): PaneParts {
  const $ = (id: string) => document.getElementById(id)!;
  return {
    node: $("pane-here"),
    top: $("pane-here").querySelector<HTMLElement>(":scope > .pane-top")!,
    head: $("pane-head"),
    who: $("pane-who"),
    controls: $("controls"),
    close: $("pane-close") as HTMLButtonElement,
    main: $("main"),
  };
}

/** A new pane's parts, made in `place` (the panes' box: the frame host's, kept there till `held` lets it go) as the
 * page's own is made (by class), its view "Loading…" till it is drawn. */
export function newPane(place: Element): PaneParts & { held: Held } {
  const got: Partial<Record<keyof PaneParts, HTMLElement>> = {};
  const ref = (k: keyof PaneParts) => (e: HTMLElement | null) => void (e && (got[k] = e));
  const held = hold(
    place,
    h(
      "section",
      { ref: ref("node"), className: "pane" },
      h(
        "div",
        { ref: ref("top"), className: "pane-top" },
        h(
          "div",
          { ref: ref("head"), className: "pane-head" },
          h("span", { ref: ref("who"), className: "pane-who" }),
          h("div", { ref: ref("controls"), className: "controls" }),
          h("button", {
            ref: ref("close"),
            className: "pane-close",
            type: "button",
            title: "Close this pane",
            "aria-label": "Close this pane",
            dangerouslySetInnerHTML: { __html: X },
          }),
        ),
      ),
      h("main", { ref: ref("main"), className: "pane-main" }, h("div", { className: "empty" }, "Loading…")),
    ),
  );
  const part = <K extends keyof PaneParts>(k: K): PaneParts[K] => madeNode(got[k], `a pane's ${k}`) as PaneParts[K];
  return {
    node: part("node"),
    top: part("top"),
    head: part("head"),
    who: part("who"),
    controls: part("controls"),
    close: part("close"),
    main: part("main"),
    held,
  };
}
