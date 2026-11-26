// LINKS clicked in the pane -- in a message, among a turn's files, in a terminal: what the page's own link routing takes
// (the compositor's features/layout/pane-links.ts) handed to it, as the panel's ui.link: a link to something in an app
// (`ag://<app>/...`), a file's path (one the agent wrote, data-path; made a file:// URL from the actor's folder, which
// the page opens in an app that shows files -- left relative where that folder isn't known here), a web page (a plain click: in a Browser of the actor's task, else a tab
// of its own). Any other click on a link is the browser's.
import { galaxia } from "../core/features";
import type { Pane } from "../core/page/types";
import { allPanes, paneAt, paneInfo } from "./pane";
import { say } from "./shim";

const plain = (ev: MouseEvent | null): boolean =>
  !ev || (!ev.button && !ev.metaKey && !ev.ctrlKey && !ev.shiftKey && !ev.altKey);
const SCHEME = /^[a-z][a-z0-9+.-]*:/i;

/** A file's path, absolute, as a file:// URL: a relative one from the pane's actor's folder; null, none known. */
function fileUrl(href: string, p: Pane | null): string | null {
  const text = href.trim();
  if (/^file:/i.test(text)) return text;
  if (SCHEME.test(text) || /^(?:\/\/|[#?~])/.test(text)) return null;
  const hash = text.indexOf("#"),
    bare = hash < 0 ? text : text.slice(0, hash),
    part = hash < 0 ? "" : text.slice(hash);
  let path = bare.split("?")[0];
  if (!path.startsWith("/")) {
    const info = paneInfo(p) as {
      cwd?: string | null;
      session?: { cwd?: string | null } | null;
    } | null;
    const base = (info && (info.cwd || info.session?.cwd)) || "";
    if (!base) return null;
    path = `${base.replace(/\/$/, "")}/${path.replace(/^\.\//, "")}`;
  }
  return `file://${encodeURI(path)}${part}`;
}

/** A link to `href` clicked in pane `p` (`path`: one marked as a file's path): handed to the page if it takes it --
 * true, the click taken. */
export function linkOpened(href: string, ev: MouseEvent | null, path = false, p: Pane | null = null): boolean {
  const text = String(href || "").trim();
  if (!text || (ev && ev.button)) return false;
  let to: string | null = null;
  if (/^ag:\/\//i.test(text)) to = text;
  else if (path || /^file:/i.test(text))
    // (a relative path whose folder the pane doesn't know: the page's to say so, or to find it)
    to = fileUrl(text, p || allPanes()[0] || null) ?? (path && !SCHEME.test(text) ? text : null);
  else if (/^https?:\/\//i.test(text) && plain(ev)) to = text;
  if (!to) return false;
  galaxia.ui.link(to).catch((e: Error) => say(e.message));
  return true;
}

/** Links clicked in the pane handed so, from now on. */
export function start(): void {
  document.addEventListener(
    "click",
    (ev) => {
      const a = ev.target instanceof Element ? ev.target.closest("a[href]") : null;
      if (!a || a.hasAttribute("download") || ev.defaultPrevented) return;
      if (!linkOpened(a.getAttribute("href") || "", ev, a.hasAttribute("data-path"), paneAt(a))) return;
      ev.preventDefault();
      ev.stopPropagation(); // a link's click: not also its message's
    },
    true,
  );
}
