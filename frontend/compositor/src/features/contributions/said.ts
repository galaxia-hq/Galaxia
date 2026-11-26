// A word to the reader of what a contribution did not do (a command its app refused, its words): a line under the top
// bar's right end, gone after a while or as it is pressed.
let shown: HTMLElement | null = null;
let timer: ReturnType<typeof setTimeout> | undefined;
export const SAID_MS = 6000;

export function said(text: string): void {
  if (!shown) {
    shown = document.createElement("div");
    shown.className = "contrib-said";
    shown.setAttribute("role", "status");
    shown.addEventListener("click", () => shown?.remove());
    document.body.append(shown);
  } else if (!shown.isConnected) document.body.append(shown);
  shown.textContent = text;
  clearTimeout(timer);
  timer = setTimeout(() => shown?.remove(), SAID_MS);
}
