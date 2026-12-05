// The bar on top of the Chat view's conversation: what of the agent's side each turn shows -- its messages, its
// thoughts, its commands, each switched on or off (shown.ts) -- and every turn folded or shown whole at once ("Collapse
// all", "Expand all": store.ts). With a panel open above the panes, the pane's head too, at its other end, as small icons
// (PaneActs.tsx): the head itself hidden, its room the chat's.
import type { ReactNode } from "react";
import { StrokeIcon } from "@galaxia/ui/Icon";
import { SHOWN, useShown } from "./shown";
import { foldsOf } from "./store";

/** Two chevrons turned in, or out: every turn folded, or shown whole. */
const COLLAPSE = "M4.5 2.75 8 6.25l3.5-3.5M4.5 13.25 8 9.75l3.5 3.5",
  EXPAND = "M4.5 6.25 8 2.75l3.5 3.5M4.5 9.75 8 13.25l3.5-3.5";

export function Tools({ actor, acts }: { actor: string; acts: ReactNode }) {
  const { on, set } = useShown();
  const folds = () => foldsOf(actor).getState();
  return (
    <div className="fl-tools" role="toolbar" aria-label="What the conversation shows">
      <span className="fl-shown" role="group" aria-label="Show">
        {SHOWN.map(([k, words]) => (
          <button
            key={k}
            type="button"
            className="fl-show"
            data-shown={k}
            aria-pressed={on[k] ? "true" : "false"}
            title={`${on[k] ? "Hide" : "Show"} the agent's ${words.toLowerCase()} in each turn`}
            onClick={() => set(k, !on[k])}
          >
            {words}
          </button>
        ))}
      </span>
      <span className="fl-alls">
        <button
          type="button"
          className="fl-all"
          data-all="collapsed"
          title="Collapse all: every earlier turn folded to your message"
          aria-label="Collapse all"
          onClick={() => folds().collapseAll()}
        >
          <StrokeIcon d={COLLAPSE} size={14} />
          <span className="w">Collapse all</span>
        </button>
        <button
          type="button"
          className="fl-all"
          data-all="expanded"
          title="Expand all: every turn shown whole, with all its messages"
          aria-label="Expand all"
          onClick={() => folds().expandAll()}
        >
          <StrokeIcon d={EXPAND} size={14} />
          <span className="w">Expand all</span>
        </button>
      </span>
      {acts}
    </div>
  );
}
