// The icons an app's contribution may name (protocol 1.4: a [[commands]], [[badges]] or [[status]] item's `icon`; the
// interface's README, "Contributions", lists them), each a stroke in a 16x16 box, as the page's own icons are: one set,
// drawn the same by whoever draws a contribution point -- the compositor, the Sidebar, Chat. A name not here is drawn
// as none.
export const CONTRIBUTION_ICONS: Readonly<Record<string, string>> = {
  bell: "M4 11V7a4 4 0 0 1 8 0v4l1.5 1.5h-11zM6.5 13.5a1.5 1.5 0 0 0 3 0",
  check: "M3.5 8.5l3 3 6-6.5",
  clock: "M8 2.5a5.5 5.5 0 1 0 0 11a5.5 5.5 0 1 0 0-11zM8 5v3.25l2 1.5",
  copy: "M5.5 5.5h7v7h-7zM10.5 5.5v-2h-7v7h2",
  eye: "M1.5 8s2.4-4.5 6.5-4.5S14.5 8 14.5 8s-2.4 4.5-6.5 4.5S1.5 8 1.5 8zM8 6a2 2 0 1 0 0 4a2 2 0 1 0 0-4z",
  file: "M4 1.75h5l3 3v9.5H4zM9 1.75v3h3",
  flag: "M3.5 14V2.5M3.5 3h8l-1.5 3 1.5 3h-8",
  folder: "M1.75 4.25h4.5l1.5 1.5h6.5v7.5H1.75z",
  link: "M6.75 9.25a2.5 2.5 0 0 0 3.5 0l2.5-2.5a2.5 2.5 0 0 0-3.5-3.5l-1 1M9.25 6.75a2.5 2.5 0 0 0-3.5 0l-2.5 2.5a2.5 2.5 0 0 0 3.5 3.5l1-1",
  list: "M5.5 4h8M5.5 8h8M5.5 12h8M2.5 4h.01M2.5 8h.01M2.5 12h.01",
  play: "M5 3.5v9l7-4.5z",
  refresh: "M13 8a5 5 0 1 1-1.5-3.55M13 2.5v3h-3",
  search: "M7 2.5a4.5 4.5 0 1 0 0 9a4.5 4.5 0 1 0 0-9zM10.25 10.25l3.25 3.25",
  send: "M2 8l12-5.5-4 11-2.5-4.5zM7.5 9l6.5-6.5",
  sparkle: "M8 1.75l1.4 4.85 4.85 1.4-4.85 1.4L8 14.25 6.6 9.4 1.75 8 6.6 6.6z",
  star: "M8 1.75l1.9 3.95 4.35.6-3.15 3.05.75 4.3L8 11.6l-3.85 2.05.75-4.3L1.75 6.3l4.35-.6z",
  tag: "M2 2h5.5l6.5 6.5-5.5 5.5L2 7.5zM5 5h.01",
  trash: "M2.5 4.25h11M6 4.25V2.5h4v1.75M3.75 4.25l.75 9.25h7l.75-9.25",
  warning: "M8 2L14.5 13.5h-13zM8 6.5v3M8 11.5h.01",
  zap: "M9 1.5L3.5 9h4l-1 5.5L12.5 7h-4z",
};

/** Contribution icon `name` as a node, `size` px square (null: no such icon -- drawn as none). */
export function contributionIcon(name: string, size = 14): SVGSVGElement | null {
  const d = CONTRIBUTION_ICONS[name];
  if (!d) return null;
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  for (const [k, v] of Object.entries({
    viewBox: "0 0 16 16",
    width: String(size),
    height: String(size),
    "aria-hidden": "true",
    fill: "none",
    stroke: "currentColor",
    "stroke-width": "1.4",
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
    class: `c-icon c-icon-${name}`,
  }))
    svg.setAttribute(k, v);
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", d);
  svg.append(path);
  return svg;
}
