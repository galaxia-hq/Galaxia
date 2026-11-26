// What comes to want the reader does for the other features (core/features/notify.ts): filled as the page starts
// (app/start.ts), before any feature starts.
import { failure } from "@galaxia/protocol";
import { notify, provide } from "../../core/features";
import { state } from "../../core/page/state";
import type { AppNotice } from "../../core/page/types";
import { openNotice } from "./notify";

export function provideNotify(): void {
  provide(notify, {
    openNotice: async (g, id, which) => {
      const group = state.home?.gatherers.find((x) => x.name === g);
      const open = ((group?.apps || {})[id]?.notices || []) as AppNotice[];
      const n = open.find((x) => x.id === which) || open.find((x) => x.key === which);
      if (!n) throw failure("not_found", `${which}: no such notification open of ${id}`);
      await openNotice(g, id, n);
    },
  });
}
