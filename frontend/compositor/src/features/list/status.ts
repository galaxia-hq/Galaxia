// AN ITEM'S STATUS, as the list says it: the home's rules (@galaxia/ui/home/status), shared with Groups and the Monitor;
// an app's notifications as the list's types have them.
import { appNotices as noticesOf } from "@galaxia/ui/home/status";
import type { AppNotice, ListCtx } from "./types";

export * from "@galaxia/ui/home/status";
export type { RowGroup as Group } from "@galaxia/ui/home/status";
/** An app instance's notifications open, newest first: none, []. */
export const appNotices = (ctx: ListCtx, gname: string, id: string): AppNotice[] =>
  noticesOf(ctx, gname, id) as AppNotice[];
