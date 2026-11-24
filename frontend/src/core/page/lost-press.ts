// THE PRESS AFTER A DRAG, in Safari: its engine (WebKit) takes the mouse to be pressed still once a drag and drop is
// over -- the drag's own release never told it otherwise -- so the next press brings a mousedown but no pointerdown, a
// pointermove in its place (https://bugs.webkit.org/show_bug.cgi?id=202287, open since 2019). What a pointerdown does
// would not be done: a menu's button (Radix's, which opens on it) left shut, a press away leaving a menu open, a pane
// not given the focus. So, after a drag that started in the page, a press that comes with no pointerdown has one
// dispatched for it, before anything hears its mousedown -- and one said done (preventDefault) holds that mousedown
// back, as a real one's would. Every other engine sends the pointerdown first, which ends the watch.
let afterDrag = false;

function pressed(ev: MouseEvent) {
  if (!afterDrag || !ev.isTrusted) return;
  afterDrag = false;
  const down = new PointerEvent("pointerdown", {
    bubbles: true,
    cancelable: true,
    composed: true,
    view: window,
    detail: ev.detail,
    pointerId: 1, // the mouse's
    pointerType: "mouse",
    isPrimary: true,
    width: 1,
    height: 1,
    pressure: 0.5,
    button: ev.button,
    buttons: ev.buttons,
    clientX: ev.clientX,
    clientY: ev.clientY,
    screenX: ev.screenX,
    screenY: ev.screenY,
    altKey: ev.altKey,
    ctrlKey: ev.ctrlKey,
    metaKey: ev.metaKey,
    shiftKey: ev.shiftKey,
  });
  if (ev.target && !ev.target.dispatchEvent(down)) {
    ev.preventDefault();
    ev.stopImmediatePropagation();
  }
}

/** What this module did as the page's script ran: a drag started in the page watched for, till the next press's
 * pointerdown or release. */
export function start(): void {
  addEventListener("dragstart", () => (afterDrag = true), true);
  addEventListener("pointerdown", () => (afterDrag = false), true);
  addEventListener("pointerup", () => (afterDrag = false), true);
  addEventListener("mousedown", pressed, true);
}
