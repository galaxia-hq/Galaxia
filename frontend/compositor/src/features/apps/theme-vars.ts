// The theme's colours handed to the apps' panels (host.ts), which have no stylesheet of the dashboard's own: each one a
// panel is given (@galaxia/tokens' PANEL_COLOURS), as the page has it now.
import { PANEL_COLOURS } from "@galaxia/tokens";
import { avatarMode } from "../../core/page/avatar";

/** The dashboard's theme, as a panel (or a popup) is told it (`galaxia.ui.theme`): its mode, and its colours. */
export interface AgTheme {
  mode: "light" | "dark";
  vars: Record<string, string>;
  /** how an actor at work is drawn: "acting" (its stage) or "simple" (the look's choice) */
  avatar: string;
}
export function theme(): AgTheme {
  const root = document.documentElement;
  const css = getComputedStyle(root);
  const picked = root.dataset.theme;
  const mode: AgTheme["mode"] =
    picked === "dark" || picked === "light"
      ? picked
      : matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light";
  return {
    mode,
    vars: Object.fromEntries(PANEL_COLOURS.map((v) => [v, css.getPropertyValue(v).trim()]).filter(([, x]) => x)),
    avatar: avatarMode,
  };
}
