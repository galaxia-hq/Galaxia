// What ag's settings do for the page's shell (core/features/settings.ts): filled as the page starts (app/start.ts),
// before any feature starts.
import { provide, settings } from "../../core/features";
import { useSettings } from "./store";

export function provideSettings(): void {
  provide(settings, {
    fileOpen: () => useSettings.getState().file.open,
    closeFile: () => useSettings.getState().closeFile(),
    load: () => useSettings.getState().load(),
  });
}
