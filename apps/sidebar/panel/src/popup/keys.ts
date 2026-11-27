// The keys asked of the page for a popup's page (a frame's own script can't take the focus from the page in every
// browser), then `el` given them -- again once the frame has them, and a few times more while its body has them instead
// (WebKit gives a frame the keys a moment after the page asks, its body in focus then, whatever was focused before).
import { galaxia } from "../frame/features";

export function takeKeys(el: () => HTMLElement | null | undefined, tries = 12): void {
  const give = () => {
    const n = el();
    if (n && n.isConnected && !n.contains(document.activeElement)) n.focus();
  };
  window.addEventListener("focus", give, { once: true });
  void galaxia.ui
    .requestFocus()
    .catch(() => {})
    .then(() => {
      give();
      let n = 0;
      const again = () => {
        if (++n > tries || (document.hasFocus() && document.activeElement !== document.body)) return;
        give();
        setTimeout(again, 50);
      };
      setTimeout(again, 50);
    });
}
