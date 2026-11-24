// A view drawn by React for code that builds nodes -- the reader's own views (agDashboard's helpers), the old page's --
// in a node of its own: the node a mount of the page's root (mounts.tsx), so its events reach React wherever the node
// is put. Such a node is often made again at each draw and the old one dropped: those off the page are let go of, but
// the newest NODES_KEPT.
import type { ReactNode } from "react";
import { flushSync } from "react-dom";
import { mountIn } from "./mounts";

/** The nodes of their own kept drawn off the page, the newest: one put back is as it was. */
export const NODES_KEPT = 200;

/** `element` drawn at once inside a new `tag` with `attrs` (its outside, as the element would have drawn it). */
export function nodeOf<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  attrs: Record<string, string>,
  element: ReactNode,
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  const mount = mountIn(node, { kind: "node", offPage: NODES_KEPT });
  flushSync(() => mount.render(element));
  return node;
}
