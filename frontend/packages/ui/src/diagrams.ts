// DIAGRAMS in a message drawn (md.ts's box), each as its writer meant it to be seen.
//
// IN MERMAID: a ```mermaid block drawn as the diagram it says (mermaidFence marks it, its source kept in data-mermaid, %-encoded;
// drawMermaid draws it). Mermaid itself loaded only once a message has one (a chunk of its own, as KaTeX is: tex.ts),
// run strict (securityLevel "strict": its labels' HTML escaped, no clicks or scripts in it; its labels SVG text, not
// HTML in the SVG), in the theme's colours,
// what it draws sanitized again (DOMPurify, as SVG). Its source still there: a "Source" button flips to it, and back.
// Drawn only once its block is closed -- one still streaming in shows as text -- and each source drawn once (kept by
// source and theme, a refusal too); one Mermaid can't read stays its text, the reason on the button's hover.
//
// IN TEXT: a block whose lines are drawn with box-drawing characters and arrows (┌─┐ │ ──▶ ▼, or ASCII ones in a block
// naming no language: --> +--) -- codeFence marks it .code-diagram (isTextDiagram) -- kept whole, never wrapped as
// other code is (a wrapped line breaks the drawing): its font made smaller until its widest line fits, down to
// MIN_SCALE of it, then scrolled sideways; fitted again as its box's width changes.

import { codeFence } from "./highlight/fence";
export { isTextDiagram } from "./highlight/fence";

/** The smallest a text diagram's font is made to fit its box: this much of its own. */
export const MIN_SCALE = 0.7;

// ---- in text

const fitted = new WeakSet<HTMLElement>();
let watching: ResizeObserver | null = null;

/** A text diagram's block made to fit its box (module doc), and fitted again as that box's width changes. */
function fitText(pre: HTMLElement): void {
  const code = pre.querySelector<HTMLElement>("code") || pre;
  code.style.fontSize = "";
  const cs = getComputedStyle(pre),
    padX = parseFloat(cs.paddingLeft) + parseFloat(cs.paddingRight);
  const need = pre.scrollWidth - padX, // (its widest line: it is never wrapped)
    room = pre.clientWidth - padX;
  if (need > room && room > 0) {
    const base = parseFloat(getComputedStyle(code).fontSize) || 13;
    code.style.fontSize = `${(Math.max(MIN_SCALE, room / need) * base).toFixed(2)}px`;
  }
  if (!fitted.has(pre)) {
    fitted.add(pre);
    watching ??= typeof ResizeObserver === "undefined" ? null : new ResizeObserver((all) => all.forEach(refit));
    watching?.observe(pre);
  }
}
const widths = new WeakMap<Element, number>();
function refit(e: ResizeObserverEntry): void {
  const w = Math.round(e.contentRect.width);
  if (widths.get(e.target) === w) return; // (its own font change: no width change)
  widths.set(e.target, w);
  if (e.target.isConnected) fitText(e.target as HTMLElement);
}

// ---- in Mermaid

/** A ```mermaid block as marked draws it (md.ts): the block as text, and -- once it is closed (`raw` ends with its
 * fence) -- marked to be drawn, its source in data-mermaid. */
export function mermaidFence(text: string, raw = ""): string {
  const block = codeFence(text, "mermaid");
  const lines = raw.trimEnd().split("\n");
  const closed = lines.length >= 2 && /^[ \t]*(?:`{3,}|~{3,})[ \t]*$/.test(lines[lines.length - 1]);
  if (!closed || !text.trim()) return block;
  // (its source %-encoded: DOMPurify drops an attribute with "-->" in it, which nearly every diagram has)
  return `<div class="md-mermaid" data-mermaid="${encodeURIComponent(text)}">${block}</div>\n`;
}

/** As much of Mermaid as is used. */
interface Mermaid {
  initialize(config: Record<string, unknown>): void;
  render(id: string, text: string): Promise<{ svg: string }>;
}
let load: () => Promise<Mermaid> = () => import("mermaid").then((m) => m.default as unknown as Mermaid);
/** (tests) What Mermaid is loaded as. */
export function setMermaidLoader(l: () => Promise<Mermaid>): void {
  load = l;
  mermaid = null;
  themed = "";
  drawn.clear();
}
let mermaid: Promise<Mermaid> | null = null,
  themed = "",
  made = 0,
  queue: Promise<unknown> = Promise.resolve();
const drawn = new Map<string, Promise<string>>(); // by theme and source: its SVG, sanitized (a refusal kept too)
const KEPT = 200;

/** The page's theme as Mermaid names its own: the panel's (data-theme on its root). */
const themeNow = (): string => (document.documentElement.dataset.theme === "light" ? "default" : "dark");

/** The SVG of `source` in `theme`, drawn by Mermaid one at a time (it lays out in the document). */
function svgOf(source: string, theme: string): Promise<string> {
  const k = `${theme}\u0000${source}`;
  let got = drawn.get(k);
  if (!got) {
    got = queue = queue
      .catch(() => {})
      .then(async () => {
        const m = await (mermaid ??= load());
        if (themed !== theme) {
          m.initialize({
            startOnLoad: false,
            securityLevel: "strict",
            suppressErrorRendering: true,
            htmlLabels: false, // (labels as SVG text: no HTML in what it draws, nothing for the sanitizing to drop)
            flowchart: { htmlLabels: false },
            theme,
            fontFamily: getComputedStyle(document.body).fontFamily,
          });
          themed = theme;
        }
        const id = `md-mermaid-${++made}`;
        try {
          const { svg } = await m.render(id, source);
          const purify = window.DOMPurify;
          return purify
            ? purify.sanitize(svg, {
                USE_PROFILES: { svg: true, svgFilters: true, html: true },
                ADD_TAGS: ["foreignObject"],
              })
            : svg;
        } finally {
          document.getElementById(id)?.remove();
          document.getElementById(`d${id}`)?.remove(); // (what Mermaid leaves in the document when it can't read one)
        }
      }) as Promise<string>;
    drawn.set(k, got);
    if (drawn.size > KEPT) drawn.delete(drawn.keys().next().value as string);
  }
  return got;
}

// The theme changed (the panel's root's data-theme): each diagram drawn drawn again in its colours.
let themeWatch: MutationObserver | null = null;
function watchTheme(): void {
  if (themeWatch || typeof MutationObserver === "undefined") return;
  let was = themeNow();
  themeWatch = new MutationObserver(() => {
    if (themeNow() === was) return;
    was = themeNow();
    for (const el of document.querySelectorAll<HTMLElement>(".md-mermaid.is-drawn")) {
      el.querySelector(":scope > .md-mermaid-drawn")?.remove();
      el.querySelector(":scope > .md-mermaid-flip")?.remove();
      el.classList.remove("is-drawn", "show-source");
      delete el.dataset.asked;
      drawMermaid(el);
    }
  });
  themeWatch.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
}

function drawMermaid(el: HTMLElement): void {
  if (el.dataset.asked) return;
  el.dataset.asked = "1";
  watchTheme();
  let source: string;
  try {
    source = decodeURIComponent(el.dataset.mermaid || "");
  } catch {
    return; // (not one mermaidFence marked)
  }
  svgOf(source, themeNow()).then(
    (svg) => {
      if (!el.isConnected) return;
      const pic = document.createElement("div");
      pic.className = "md-mermaid-drawn";
      pic.innerHTML = svg; // (Mermaid's strict SVG, sanitized again: svgOf)
      el.prepend(pic, flip(el));
      el.classList.add("is-drawn");
    },
    (err: Error) => {
      if (!el.isConnected) return;
      el.classList.add("is-unread");
      el.title = `Mermaid couldn't draw this: ${String(err?.message || err).split("\n")[0]}`;
    },
  );
}

/** The button flipping a drawn diagram to its source, and back. */
function flip(el: HTMLElement): HTMLButtonElement {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "md-mermaid-flip";
  b.textContent = "Source";
  b.title = "Show the diagram's source";
  b.addEventListener("click", (ev) => {
    ev.stopPropagation();
    const source = el.classList.toggle("show-source");
    b.textContent = source ? "Diagram" : "Source";
    b.title = source ? "Show the diagram" : "Show the diagram's source";
  });
  return b;
}

// ---- both

/** The diagrams in `box` (a message drawn) drawn (module doc). */
export function drawDiagrams(box: HTMLElement): void {
  if (!box.isConnected) {
    // (a box made before it is put in its pane, md.ts's markdown(): laid out once it is there)
    requestAnimationFrame(() => {
      if (box.isConnected) drawDiagrams(box);
    });
    return;
  }
  for (const pre of box.querySelectorAll<HTMLElement>(".code-box.code-diagram > pre")) fitText(pre);
  for (const el of box.querySelectorAll<HTMLElement>(".md-mermaid")) drawMermaid(el);
}
