// The pop-ups (notify.ts pops them up): each what wants the reader, for POP_SECONDS -- longer while the pointer is on it
// -- a click opening what it is about, its × putting it away, an app's notification's actions under it (what apps offer
// at the contribution point `notice`); the latest POP_MOST. In a box of their own (`mountPops`: #pops), drawn by
// whoever hosts them, told the box's height as it changes (`sized`: a frame in the screen's corner asks for it).
import { useEffect, useLayoutEffect, useRef, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { create } from "zustand";
import type { Face } from "./words";

export const POP_SECONDS = 8;
export const POP_MOST = 3;

/** An action on a pop-up: its words, what it does. */
export interface PopAction {
  title: string;
  run(): void;
}
/** A pop-up: what it is about (`want`, its token), its class (why it wants the reader), its words, its face, what its
 * click does, its actions. */
export interface Pop {
  want: string;
  cls: string;
  title: string;
  line: string;
  where: string;
  /** its open button's title */
  tip: string;
  face: Face;
  open(): void;
  actions?: PopAction[];
  /** its own, so the same thing popped up again is a new pop-up (its time started over) */
  n: number;
}

interface Pops {
  pops: Pop[];
}
export const usePops = create<Pops>()(() => ({ pops: [] }));
let made = 0;
const away = (p: Pop) => usePops.setState((s) => ({ pops: s.pops.filter((q) => q !== p) }));

/** The apps' icon (the page's core/page/icons.ts's ICONS.app): four squares. */
const APP_ICON =
  "M3.5 2.5h3a1 1 0 0 1 1 1v3a1 1 0 0 1-1 1h-3a1 1 0 0 1-1-1v-3a1 1 0 0 1 1-1zM9.5 2.5h3a1 1 0 0 1 1 1v3a1 1 0 0 1-1 1h-3" +
  "a1 1 0 0 1-1-1v-3a1 1 0 0 1 1-1zM3.5 8.5h3a1 1 0 0 1 1 1v3a1 1 0 0 1-1 1h-3a1 1 0 0 1-1-1v-3a1 1 0 0 1 1-1zM9.5 8.5h3" +
  "a1 1 0 0 1 1 1v3a1 1 0 0 1-1 1h-3a1 1 0 0 1-1-1v-3a1 1 0 0 1 1-1z";

/** A harness's mark, its SVG as harness_kit has it -- parsed, not set as markup -- or a grey circle with "?". */
function HarnessMark({ svg, label }: { svg: string | null; label: string }) {
  const box = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    const node = box.current;
    if (!node || !svg) return;
    const root = new DOMParser().parseFromString(svg, "image/svg+xml").documentElement;
    if (root && root.nodeName === "svg") {
      const s = document.importNode(root, true);
      s.querySelectorAll("title, script").forEach((t) => t.remove());
      s.setAttribute("aria-hidden", "true");
      node.replaceChildren(s);
    }
  }, [svg]);
  return (
    <span className="logo harness" ref={box} role="img" aria-label={label} title={label}>
      {svg ? null : (
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="12" r="12" fill="#898781" />
          <text x="12" y="16" textAnchor="middle" fill="#fff" fontSize="12" fontWeight="700" fontFamily="system-ui">
            ?
          </text>
        </svg>
      )}
    </span>
  );
}

function FaceOf({ face }: { face: Face }) {
  if (face.kind === "avatar")
    return (
      <span className="logo avatar">
        <img src={face.src} alt="" draggable={false} />
      </span>
    );
  if (face.kind === "harness") return <HarnessMark svg={face.svg} label={face.label} />;
  return (
    <span className="logo app-face" title={face.title}>
      {face.kind === "mark" ? (
        <img src={face.src} alt="" draggable={false} />
      ) : (
        <svg
          viewBox="0 0 16 16"
          width="16"
          height="16"
          aria-hidden="true"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d={APP_ICON} />
        </svg>
      )}
    </span>
  );
}

function PopUp({ pop }: { pop: Pop }) {
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const stop = () => {
    if (timer.current) clearTimeout(timer.current);
  };
  const later = () => {
    stop();
    timer.current = setTimeout(() => away(pop), POP_SECONDS * 1000);
  };
  useEffect(() => {
    later();
    return stop;
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, as it pops up
  }, []);
  return (
    <div className={`pop ${pop.cls}`} data-want={pop.want} role="status" onPointerEnter={stop} onPointerLeave={later}>
      <button
        className="pop-open"
        type="button"
        title={pop.tip}
        onClick={() => {
          away(pop);
          pop.open();
        }}
      >
        <span className="pop-face">
          <FaceOf face={pop.face} />
          <i className={`pop-dot ${pop.cls}`} aria-hidden="true" />
        </span>
        <span className="pop-tx">
          <b>{pop.title}</b>
          {pop.line ? <span className="pop-line">{pop.line}</span> : null}
          <span className="pop-where">{pop.where}</span>
        </span>
      </button>
      <button
        className="pop-x"
        type="button"
        title="Dismiss"
        aria-label={`Dismiss: ${pop.title}`}
        onClick={() => away(pop)}
      >
        {/* the circled cross of the page's core/page/icons.ts's closeIcon */}
        <svg
          viewBox="0 0 16 16"
          width="12"
          height="12"
          aria-hidden="true"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
        >
          <circle cx="8" cy="8" r="6" />
          <line x1="5.8" y1="5.8" x2="10.2" y2="10.2" />
          <line x1="10.2" y1="5.8" x2="5.8" y2="10.2" />
        </svg>
      </button>
      {pop.actions && pop.actions.length ? (
        <span className="pop-acts">
          {pop.actions.map((a, i) => (
            <button
              key={i}
              className="pop-act"
              type="button"
              onClick={() => {
                away(pop);
                a.run();
              }}
            >
              {a.title}
            </button>
          ))}
        </span>
      ) : null}
    </div>
  );
}

function PopsList({ box, sized }: { box: HTMLElement; sized?: (px: number) => void }) {
  const pops = usePops((s) => s.pops);
  const told = useRef(-1);
  useLayoutEffect(() => {
    if (!sized) return;
    const px = pops.length ? Math.ceil(box.getBoundingClientRect().height) : 0;
    if (px === told.current) return;
    told.current = px;
    sized(px);
  });
  return pops.map((p) => <PopUp key={p.n} pop={p} />);
}

/** The pop-ups drawn in `box` (made a region: "Notifications") by `render` -- at once, inside flushSync -- `sized`
 * told the box's height each time it changes (0: none shown). */
export function mountPops(box: HTMLElement, render: (element: ReactNode) => void, sized?: (px: number) => void): void {
  box.classList.add("pops");
  box.id = "pops";
  box.setAttribute("role", "region");
  box.setAttribute("aria-label", "Notifications");
  flushSync(() => render(<PopsList box={box} sized={sized} />));
}

/** Popped up: the one about the same thing before it put away, the oldest past POP_MOST too; drawn at once. */
export function popUp(pop: Omit<Pop, "n">): void {
  const p = { ...pop, n: ++made };
  flushSync(() =>
    usePops.setState((s) => ({ pops: [...s.pops.filter((q) => q.want !== p.want), p].slice(-POP_MOST) })),
  );
}
