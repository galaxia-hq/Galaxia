// What the apps' host does for the other features (core/features/apps.ts): filled as the page starts (app/start.ts),
// before any feature starts.
import { apps, provide } from "../../core/features";
import { inSlot, load, named, readYet } from "./host";

export function provideApps(): void {
  provide(apps, {
    load: (gatherer) => load(gatherer),
    readYet,
    named: (name) => named(name),
    inSlot: (slot) => inSlot(slot),
  });
}
