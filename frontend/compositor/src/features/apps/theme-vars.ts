// The theme's colours handed to the apps' panels (host.ts), which have no stylesheet of the dashboard's own.
/** The theme's colours a panel is given, as the dashboard's own page has them now: every one a panel's stylesheet
 * reads (each falls back to its light value where it is not given, so one left out stays light in the dark theme). */
export const THEME_VARS = [
  "--page",
  "--surface",
  "--side",
  "--ink",
  "--ink-2",
  "--muted",
  "--grid",
  "--axis",
  "--ring",
  "--wash",
  "--good",
  "--warning",
  "--critical",
  "--selected",
  "--md-link",
  "--md-code",
  "--hl-com",
  "--hl-kw",
  "--hl-str",
  "--hl-num",
  "--hl-fn",
  "--hl-prop",
  "--hl-meta",
  "--hl-bg",
  "--scroll",
  "--s1",
  "--s2",
  "--s3",
  "--s4",
  "--s5",
  "--s6",
  "--s7",
  "--term-dim",
  "--term-link",
  "--term-accent",
  "--term-bash",
  "--term-code",
  "--term-err",
  "--term-ok",
  "--term-rule",
  "--term-run",
];

/** The dashboard's theme, as a panel (or a popup) is told it (`galaxia.ui.theme`): its mode, and its colours. */
export interface AgTheme {
  mode: "light" | "dark";
  vars: Record<string, string>;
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
    vars: Object.fromEntries(THEME_VARS.map((v) => [v, css.getPropertyValue(v).trim()]).filter(([, x]) => x)),
  };
}
