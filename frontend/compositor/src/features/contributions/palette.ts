// THE COMMAND PALETTE (protocol 1.4): every command an app lists there (its manifest's `palette`), found by typing its
// title or its app's name, run with Enter or a click -- given nothing but that it was picked in the palette ({point:
// "palette"}). Opened by its key, ⌘⇧Space on a Mac and Ctrl+Shift+Space elsewhere -- no browser's and no key of the
// page's own: not ⌘K (Firefox's search), ⌘⇧P (Firefox's private window), ⌘⇧A (Chrome's tab search), F1 (help) --
// pressed on the page or in a panel (the panel kit hands the page its keys with ⌘ or Ctrl), or by the top bar's button;
// closed by Esc, a press outside it, or a command run.
import { contributionIcon } from "@galaxia/ui/contribution-icons";
import type { Offered } from "../../core/features/contributions";
import { paletteCommands } from "./points";

export const IS_MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");
/** The palette's key, as the reader reads it. */
export const KEY_SAID = IS_MAC ? "⌘⇧Space" : "Ctrl+Shift+Space";

/** Whether a key press is the palette's. */
export const isPaletteKey = (ev: Pick<KeyboardEvent, "code" | "key" | "shiftKey" | "altKey" | "metaKey" | "ctrlKey">) =>
  (ev.code === "Space" || ev.key === " ") &&
  ev.shiftKey &&
  !ev.altKey &&
  (IS_MAC ? ev.metaKey && !ev.ctrlKey : ev.ctrlKey && !ev.metaKey);

/** The commands whose title, or app's name, holds every word typed -- a title starting so first. */
export function matching(all: Offered[], typed: string): Offered[] {
  const words = typed.toLowerCase().split(/\s+/).filter(Boolean);
  const said = (o: Offered) => `${o.title} ${o.label}`.toLowerCase();
  const found = all.filter((o) => words.every((w) => said(o).includes(w)));
  const first = (o: Offered) => (words.length && o.title.toLowerCase().startsWith(words[0]!) ? 0 : 1);
  return found
    .map((o, i) => [o, i] as const)
    .sort((a, b) => first(a[0]) - first(b[0]) || a[1] - b[1])
    .map(([o]) => o);
}

let open: { back: HTMLElement; done: () => void } | null = null;

export const isOpen = (): boolean => !!open;

/** The palette closed, if it is open. */
export function closePalette(): void {
  open?.done();
}

/** The palette opened (again: left as it is). */
export function openPalette(): void {
  if (open) return;
  const was = document.activeElement as HTMLElement | null;
  const back = document.createElement("div");
  back.className = "palette-back";
  const box = document.createElement("div");
  box.className = "palette";
  box.setAttribute("role", "dialog");
  box.setAttribute("aria-label", "Commands");
  const q = document.createElement("input");
  q.className = "palette-q";
  q.type = "text";
  q.placeholder = "Run a command…";
  q.setAttribute("aria-label", "Run a command");
  q.setAttribute("role", "combobox");
  q.setAttribute("aria-controls", "palette-list");
  q.setAttribute("aria-expanded", "true");
  q.autocomplete = "off";
  q.spellcheck = false;
  const list = document.createElement("ul");
  list.className = "palette-list";
  list.id = "palette-list";
  list.setAttribute("role", "listbox");
  box.append(q, list);
  back.append(box);
  document.body.append(back);
  let all: Offered[] = [];
  let shown: Offered[] = [];
  let at = 0;
  const draw = () => {
    all = paletteCommands(); // (as they are now: one that came while it is open, there)
    shown = matching(all, q.value);
    at = Math.min(at, Math.max(0, shown.length - 1));
    list.replaceChildren(
      ...(shown.length
        ? shown.map((o, i) => {
            const li = document.createElement("li");
            li.setAttribute("role", "option");
            li.id = `palette-${i}`;
            li.setAttribute("aria-selected", String(i === at));
            li.dataset.app = o.app;
            li.dataset.command = o.command;
            const icon = contributionIcon(o.icon, 15);
            const mark = document.createElement("span");
            mark.className = "palette-icon";
            if (icon) mark.append(icon);
            const title = document.createElement("span");
            title.className = "palette-title";
            title.textContent = o.title;
            const app = document.createElement("span");
            app.className = "palette-app";
            app.textContent = o.label;
            li.append(mark, title, app);
            li.addEventListener("pointerdown", (ev) => ev.preventDefault()); // (the box keeps the focus)
            li.addEventListener("click", () => pick(o));
            return li;
          })
        : [
            Object.assign(document.createElement("li"), {
              className: "palette-none",
              textContent: all.length ? "No command matches" : "No commands yet: an app you install may add some",
            }),
          ]),
    );
    q.setAttribute("aria-activedescendant", shown.length ? `palette-${at}` : "");
    list.querySelector<HTMLElement>("[aria-selected=true]")?.scrollIntoView?.({ block: "nearest" });
  };
  const pick = (o: Offered) => {
    done(false);
    void o.run();
  };
  const done = (back_ = true) => {
    if (!open) return;
    open = null;
    back.remove();
    document.removeEventListener("pointerdown", away, true);
    if (back_ && was && was.isConnected) was.focus();
  };
  const away = (ev: PointerEvent) => {
    if (!(ev.target instanceof Node) || !box.contains(ev.target)) done();
  };
  q.addEventListener("input", () => {
    at = 0;
    draw();
  });
  q.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") {
      ev.preventDefault();
      ev.stopPropagation();
      done();
    } else if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      ev.preventDefault();
      if (shown.length) at = (at + (ev.key === "ArrowDown" ? 1 : shown.length - 1)) % shown.length;
      draw();
    } else if (ev.key === "Enter" && !ev.isComposing) {
      ev.preventDefault();
      const o = shown[at];
      if (o) pick(o);
    }
  });
  document.addEventListener("pointerdown", away, true);
  open = { back, done: () => done() };
  draw();
  q.focus();
}

/** Its key heard, on the page and from panels (the kit's keys: a keydown the page dispatches). */
export function startPalette(): void {
  document.addEventListener(
    "keydown",
    (ev) => {
      if (!isPaletteKey(ev) || ev.defaultPrevented) return;
      ev.preventDefault();
      ev.stopPropagation();
      if (open) closePalette();
      else openPalette();
    },
    true,
  );
}
