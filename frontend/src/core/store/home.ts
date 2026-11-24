// The home as the page's stream sends it (application_layer/dashboard/api/stream.py): whole first, with its version, then as patches
// (core/api/home-patch.ts). Kept here as the server sent it, and handed to the page as a copy of its own, which the
// page's modules change as they take it (an actor's key, an app's words, a notification dismissed here): each object no
// patch reached handed as the same object as before, so what compares the home's objects -- React's checks, the old
// code's -- sees what did not change.
import { PatchError, applyHomePatch } from "../api/home-patch";
import type { Home, HomePatch } from "../api/types";

export class SyncedHome {
  /** The version of the home the stream sent last: null before its first, or for a home sent with none. */
  v: number | null = null;
  private sent: Home | null = null; // that home, as the server sent it
  private copies = new WeakMap<object, unknown>(); // each object of it: the page's copy

  /** The stream's `home` (the home whole, with its `v`): the page's copy of it. */
  whole(data: Home & { v?: number }): Home {
    const { v, ...home } = data;
    this.v = typeof v === "number" ? v : null;
    this.sent = home as Home;
    return this.copy(this.sent);
  }

  /** A `home-patch`: the page's copy of the home it makes -- null where it can't be made from the home sent here (not
   * its base, or changes that don't fit it), the page then given the home whole again (its stream opened again). */
  patch(got: HomePatch): Home | null {
    if (this.sent === null || this.v === null || got.base !== this.v) return null;
    try {
      this.sent = applyHomePatch(this.sent, got.changes);
    } catch (err) {
      if (err instanceof PatchError) return null;
      throw err;
    }
    this.v = got.v;
    return this.copy(this.sent);
  }

  /** The page's copy of a value of the home sent: made once for each object, every later home handed the same. */
  private copy<T>(value: T): T {
    if (value === null || typeof value !== "object") return value;
    const had = this.copies.get(value);
    if (had !== undefined) return had as T;
    const made = Array.isArray(value)
      ? value.map((item) => this.copy(item))
      : Object.fromEntries(Object.entries(value).map(([k, item]) => [k, this.copy(item)]));
    this.copies.set(value, made);
    return made as T;
  }
}
