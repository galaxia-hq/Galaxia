// What live_docs/ asks of the other parts (DESIGN.md, step 15, section 2: live_docs/ keeps files shared live -- one
// document per file whatever app opened it, the rooms, the edit guard's answer -- around the merge library,
// @galaxia/livedocs). A service no part imports: it registers its answers with the gate and its routes with
// connections/http/, and main.ts hands it these, so it could be a process of its own.

/** An app's backend's answer to a request (apps/': a backend's `request`), as live_docs/ reads one. */
export interface AppAnswer {
  status: number;
  body: Buffer;
}

export interface DocsNeeds {
  /** Why agent `channel` of `gatherer` must not change `path` with its harness's own edit tools: the first refusal of
   * an app it is attached to that asks `edit_guard`; null: it may (apps/' Host.guard). */
  guard(gatherer: string, channel: string, path: string): Promise<string | null>;
  /** App `app`'s backend asked `method path?query`, bound to no instance (apps/' Host.request): what Chat's backend
   * makes of an agent's turns (chat_turns.py's `ask`). Throws what its start or its answer throws. */
  request(app: string, method: string, path: string, query: Record<string, string>): Promise<AppAnswer>;
}

/** What live_docs/ asks of apps/' Host, in its shape (main.ts hands apps/' own): its guard, and a backend asked a
 * request
 * bound to no instance. */
export interface AppsAsked {
  guard(gatherer: string, channel: string, path: string): Promise<string | null>;
  request(
    app: string,
    instance: null,
    method: string,
    path: string,
    query: Record<string, string>,
    body: Buffer,
  ): Promise<AppAnswer>;
}
