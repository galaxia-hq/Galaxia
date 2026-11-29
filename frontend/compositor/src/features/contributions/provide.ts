// What the contributions do for the other features: the commands offered in the menu of a point (offeredAt), told
// each time what is contributed changes, a contribution icon as a node.
import { contributionIcon } from "@galaxia/ui/contribution-icons";
import { offeredAt } from "./points";
import { onChange } from "./store";

export const contributions = {
  at: offeredAt,
  onChange,
  icon: (name: string, size?: number): Element | null => contributionIcon(name, size),
};
