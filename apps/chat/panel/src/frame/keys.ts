// THE PAGE'S OWN KEYS, pressed in Chat's frame: the page's global shortcuts win over the frame's own editing, as they did
// in the page's own pane -- each the page's to act on (the kit hands it any Ctrl/⌘ key the frame leaves), its default
// here kept from happening: ⌃T transposing two letters in the message box, say. They are, as the page has them:
//
//   ⌃T, ⌃W        a Mac's: a new screen tab, the tab closed (the compositor's features/layout/new-tab.ts)
//   ⌃Tab, ⌃⇧Tab   the next screen tab, the one before (in the desktop app: features/layout/panes.ts)
//   ⌘⇧Space       the command palette (Ctrl+Shift+Space off a Mac: features/contributions/palette.ts)
//
// In the Terminal (xterm), its own, as the page left them there: the terminal takes them (they are the shell's keys)
// and the kit hands none of what it took to the page.
const MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");

/** Whether a key pressed is one of the page's own (above). */
export function isPageKey(ev: KeyboardEvent): boolean {
  if (ev.isComposing) return false;
  const k = String(ev.key).toLowerCase();
  if (MAC && ev.ctrlKey && !ev.metaKey && !ev.altKey && !ev.shiftKey && (k === "t" || k === "w")) return true;
  if (ev.ctrlKey && !ev.metaKey && !ev.altKey && ev.key === "Tab") return true;
  return (
    (ev.code === "Space" || ev.key === " ") &&
    ev.shiftKey &&
    !ev.altKey &&
    (MAC ? ev.metaKey && !ev.ctrlKey : ev.ctrlKey && !ev.metaKey)
  );
}

/** From now on: the page's keys kept from the frame's own editing -- after the kit, which hands them to the page (its
 * listener, on the window too, came first). */
export function start(): void {
  window.addEventListener("keydown", (ev) => {
    if (ev.defaultPrevented || !isPageKey(ev)) return;
    if (ev.target instanceof Element && ev.target.closest(".xterm")) return; // (the terminal's own)
    ev.preventDefault();
  });
}
