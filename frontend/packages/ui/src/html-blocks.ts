// LIVE HTML in an agent's reply: a ```html block -- its info string just "html" -- drawn as the page it is, for a plot,
// a visualization, anything shown more easily in HTML than in text. ```html source (any word after "html") stays code.
//
// WHERE: only a box drawn as an agent's reply to the user asks for it (Markdown's `live`: Chat's Reply.tsx) -- never a
// user's message, another session's, a thought, the Transcript, History, nor a file's markdown elsewhere. Elsewhere the
// block is code, as before: htmlFence marks a closed one (data-html, its text %-encoded) and only drawHtmlBlocks draws.
//
// HOW: in an iframe of its own, sandboxed with scripts allowed but not its own origin (SANDBOX: no allow-same-origin),
// so it runs as a page on an origin of its own -- "null" -- as a page an agent serves on a port of its own would: it
// can't reach Chat's document, its storage or its connection to the platform; Chat, the page around it and the panel
// kit take a postMessage only from the window and origin they expect (frame/shim.ts, host.ts, galaxia.js), which
// this frame is not; and the platform takes a write only from its own page (connections/http/own_page.ts). It may load
// from the internet, as such a page may (a chart library from a CDN). Its links open apart (base target _blank, popups
// out of the sandbox); no forms sent, no dialogs, no top navigation.
//
// LOOK: its page told the theme (data-theme on its <html>, color-scheme), Chat's text colour and font, a transparent
// background, no margin -- each its own CSS may change. As tall as its content says (its own script posts its height,
// taken only from that frame's own window: START_PX till it does, MIN_PX to MAX_PX, past that it scrolls in itself).
// A "Source" button flips it to its code, and back ("Page").
//
// WHEN: drawn only once its block is closed -- one still streaming in is code, so no script runs on half a page -- and
// its frame made only once the block comes near the view (an IntersectionObserver): a long conversation's blocks don't
// all run. Drawn again as the theme changes. KEPT as its message is drawn again -- a reply streaming on after the
// block, Chat's redraws -- not loaded again: setKeeping sets a box's HTML with each page drawn in it moved into the
// block of the same HTML in the new (moveBefore, which keeps a frame's page; where a browser has none, it loads again).
import { codeFence, fenceClosed } from "./highlight/fence";

/** What the frame may do: run its scripts, open its links apart -- not its own origin, forms, dialogs or the top. */
export const SANDBOX = "allow-scripts allow-popups allow-popups-to-escape-sandbox";
export const START_PX = 400;
export const MIN_PX = 24;
export const MAX_PX = 1600;
/** What a frame's page posts its height under. */
const SAID = "galaxia-html-height";

/** Whether a fenced block's info string asks for a live page: just "html". */
export const isLiveHtml = (lang: string | null | undefined): boolean => /^html$/i.test((lang || "").trim());

/** A ```html block as marked draws it (md.ts): the block as code, and -- once it is closed (`raw` ends with its fence)
 * -- marked to be drawn live where that is asked (drawHtmlBlocks), its text in data-html. */
export function htmlFence(text: string, raw = ""): string {
  const block = codeFence(text, "html");
  if (!fenceClosed(raw) || !text.trim()) return block;
  // (%-encoded, as Mermaid's source is: DOMPurify drops an attribute with "-->" in it -- an HTML comment's end)
  return `<div class="md-html" data-html="${encodeURIComponent(text)}">${block}</div>\n`;
}

/** How Chat looks, told to the page: its theme, text colour and font. */
interface Look {
  theme: "light" | "dark";
  color: string;
  font: string;
}

// The page's own script: its height posted to Chat whenever its content's changes.
const REPORTER =
  `(function(){var last=-1;function post(){var d=document.documentElement,b=document.body,` +
  `h=Math.ceil(Math.max(d.getBoundingClientRect().height,b?b.getBoundingClientRect().bottom:0));` +
  `if(h!==last){last=h;parent.postMessage({said:"${SAID}",height:h},"*");}}` +
  `addEventListener("DOMContentLoaded",function(){if(window.ResizeObserver){var r=new ResizeObserver(post);` +
  `r.observe(document.documentElement);if(document.body)r.observe(document.body);}post();});` +
  `addEventListener("load",post);})();`;

/** The page a block's `html` is drawn as: told how Chat looks (module doc), its height reported, then the block -- a
 * fragment or a whole document, which the parser merges into this one (its <html>'s attributes, its head's parts). */
export function pageOf(html: string, look: Look): string {
  const safe = (v: string) => v.replace(/[<>{};]/g, ""); // (computed styles: nothing to break out of the style with)
  return (
    `<!doctype html><html data-theme="${look.theme}"><head><meta charset="utf-8"><base target="_blank">` +
    `<style>:root{color-scheme:${look.theme}}html,body{margin:0;background:transparent}` +
    `body{color:${safe(look.color)};font:14px/1.5 ${safe(look.font)}}</style>` +
    `<script>${REPORTER}</script>` +
    html
  );
}

const themeNow = (): Look["theme"] => (document.documentElement.dataset.theme === "light" ? "light" : "dark");
const html = new WeakMap<HTMLIFrameElement, string>(); // each frame's block's HTML
const clamp = (h: number) => Math.min(MAX_PX, Math.max(MIN_PX, Math.round(h)));

/** The frame's page (re)loaded, in Chat's look now. */
function load(frame: HTMLIFrameElement): void {
  const box = frame.parentElement || document.body;
  const cs = getComputedStyle(box);
  const theme = themeNow();
  frame.style.colorScheme = theme; // (the same as its page's: else the browser paints an opaque backdrop behind it)
  frame.srcdoc = pageOf(html.get(frame) || "", { theme, color: cs.color, font: cs.fontFamily });
  frame.dataset.loaded = theme;
}

// One listener for every frame's height: a message counts only from a frame's own window, and sets only its height.
let listening = false;
function listen(): void {
  if (listening) return;
  listening = true;
  window.addEventListener("message", (ev: MessageEvent) => {
    const m = ev.data as { said?: unknown; height?: unknown } | null;
    if (!m || m.said !== SAID || typeof m.height !== "number" || !Number.isFinite(m.height)) return;
    for (const f of document.querySelectorAll<HTMLIFrameElement>("iframe.md-html-frame"))
      if (f.contentWindow && f.contentWindow === ev.source) {
        const edges = f.offsetHeight - f.clientHeight; // (its border, where its box's height counts it: Chat's)
        f.style.height = `${clamp(m.height) + Math.max(0, edges)}px`;
        return;
      }
  });
}

let seeing: IntersectionObserver | null = null;

// The theme changed (the panel's root's data-theme): each page loaded drawn again in its colours.
let themeWatch: MutationObserver | null = null;
function watchTheme(): void {
  if (themeWatch || typeof MutationObserver === "undefined") return;
  themeWatch = new MutationObserver(() => {
    const theme = themeNow();
    for (const f of document.querySelectorAll<HTMLIFrameElement>("iframe.md-html-frame"))
      if (f.dataset.loaded && f.dataset.loaded !== theme) load(f);
  });
  themeWatch.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
}

/** The button flipping a page to its code, and back. */
function flip(el: HTMLElement): HTMLButtonElement {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "md-html-flip";
  b.textContent = "Source";
  b.title = "Show the page's HTML";
  b.addEventListener("click", (ev) => {
    ev.stopPropagation();
    const source = el.classList.toggle("show-source");
    b.textContent = source ? "Page" : "Source";
    b.title = source ? "Show the page" : "Show the page's HTML";
  });
  return b;
}

/** A marked block drawn: its frame made, and loaded, once it is near the view. */
function drawOne(el: HTMLElement): void {
  el.dataset.asked = "1";
  if (typeof IntersectionObserver === "undefined") return mount(el);
  seeing ??= new IntersectionObserver(
    (all) => {
      for (const e of all)
        if (e.isIntersecting) {
          seeing!.unobserve(e.target);
          if (e.target.isConnected) mount(e.target as HTMLElement);
        }
    },
    { rootMargin: "600px 0px" },
  );
  seeing.observe(el);
}

function mount(el: HTMLElement): void {
  if (el.classList.contains("is-drawn")) return;
  let text: string;
  try {
    text = decodeURIComponent(el.dataset.html || "");
  } catch {
    return; // (not one htmlFence marked)
  }
  const frame = document.createElement("iframe");
  frame.className = "md-html-frame";
  frame.setAttribute("sandbox", SANDBOX);
  frame.setAttribute("referrerpolicy", "no-referrer");
  frame.title = "A page the agent wrote";
  frame.style.height = `${START_PX}px`;
  html.set(frame, text);
  el.prepend(frame, flip(el));
  el.classList.add("is-drawn");
  load(frame);
}

type Movable = Element & { moveBefore?: (node: Node, child: Node | null) => void };

/** `box`'s HTML set to `next`, each page drawn in it kept (module doc, KEPT): moved into the block of the same HTML in
 * the new, which it stands in for; one with none there goes. */
export function setKeeping(box: HTMLElement, next: string): void {
  for (const el of box.querySelectorAll(".md-html[data-asked]:not(.is-drawn)")) seeing?.unobserve(el);
  const drawn = [...box.querySelectorAll<HTMLElement>(".md-html.is-drawn")];
  const parent = box.parentElement as Movable | null;
  if (!drawn.length || !box.isConnected || !parent || typeof parent.moveBefore !== "function") {
    box.innerHTML = next;
    return;
  }
  const hold = document.createElement("div") as HTMLDivElement & Movable;
  hold.hidden = true;
  parent.insertBefore(hold, box.nextSibling);
  for (const el of drawn) hold.moveBefore!(el, null); // (connected all along: its page kept)
  box.innerHTML = next;
  for (const el of box.querySelectorAll<HTMLElement>(".md-html")) {
    const same = drawn.find((d) => d.parentElement === hold && d.dataset.html === el.dataset.html);
    if (!same) continue;
    (el.parentElement as Movable).moveBefore!(same, el);
    el.remove();
  }
  hold.remove();
}

/** The ```html blocks in `box` -- an agent's reply drawn -- drawn live (module doc). */
export function drawHtmlBlocks(box: HTMLElement): void {
  if (!box.isConnected) {
    // (a box made before it is put in its pane: drawn once it is there)
    requestAnimationFrame(() => {
      if (box.isConnected) drawHtmlBlocks(box);
    });
    return;
  }
  const blocks = box.querySelectorAll<HTMLElement>(".md-html:not([data-asked])");
  if (!blocks.length) return;
  listen();
  watchTheme();
  for (const el of blocks) drawOne(el);
}
