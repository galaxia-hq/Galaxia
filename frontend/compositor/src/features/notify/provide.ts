// What comes to want the reader does for the other features (core/features/notify.ts): filled as the page starts
// (app/start.ts), before any feature starts.
import { notify, provide } from "../../core/features";
import { openNoticeOf } from "./page";

export function provideNotify(): void {
  provide(notify, { openNotice: openNoticeOf });
}
