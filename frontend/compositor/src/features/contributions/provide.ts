// What the contributions do for the other features (core/features/contributions.ts): filled as the page starts
// (app/start.ts), before any feature starts.
import { contributionIcon } from "@galaxia/ui/contribution-icons";
import { contributions, provide } from "../../core/features";
import { openPalette } from "./palette";
import { badgesOf, offeredAt } from "./points";
import { onChange } from "./store";

export function provideContributions(): void {
  provide(contributions, {
    at: offeredAt,
    badges: badgesOf,
    onChange,
    icon: (name, size) => contributionIcon(name, size),
    palette: openPalette,
  });
}
