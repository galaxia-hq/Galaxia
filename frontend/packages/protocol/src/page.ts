// A panel and the page around it: the messages between a panel's frame and the dashboard's page, by postMessage to the
// page's origin alone -- the `ui` calls that act on the page in front of the user, and the kit's own ("_..."); the page's
// answers; and what the page tells the panel on its own. The page's side is frontend/compositor's features/apps/host.ts.
//
//   panel -> page   {ag: 1, id, op, args}          a call (`op`: a `ui` call's name, or the kit's own: OPS), answered;
//                   {ag: 1, op, args}              told, not answered
//   page -> panel   {ag: 1, re, ok: true, value}   a call's answer (a popup's MessagePort with it, where it hands one)
//                   {ag: 1, re, ok: false, error}  its refusal
//                   {ag: 1, push, value}           told on its own: PUSHES
/** What marks a message as one of these (any other message on the window is not). */
export const MARK = 1;

/** The kit's own calls of the page's: the panel's hello (`_hello`, its instance and what the page serves) and its
 * connection's id told (`_ready`); a key or a press it leaves to the page (`_key`, `_pressed`); a popup's (1.3). */
export const OPS = ["_hello", "_ready", "_key", "_pressed", "_popup_close", "_popup_hover", "_popup_size"] as const;

/** What the page tells a panel on its own: its theme, the agent in focus, the group's actors, a native page's still
 * picture, the panel's mode (1.3), the room its buttons take at its top right, a popup's place or end, a popup opened. */
export const PUSHES = ["theme", "selection", "actors", "still", "mode", "corner", "popup", "opened"] as const;
export type Push = (typeof PUSHES)[number];

/** A panel's message to the page. */
export interface ToPage {
  ag: typeof MARK;
  id?: number;
  op: string;
  args: Record<string, unknown>;
}

/** The page's message to a panel. */
export interface FromPage {
  ag: typeof MARK;
  re?: number;
  ok?: boolean;
  value?: unknown;
  error?: string;
  push?: Push;
}

/** How long a call of the page's waits for its answer, in ms, before it fails: a page reloaded or gone between the call
 * and its answer never answers it. */
export const PAGE_WAIT = 30000;

/** The panel's side of its calls of the page's: each by its id, answered by `answered`, failed after PAGE_WAIT. */
export class PageCalls {
  readonly #post: (m: ToPage) => void;
  #seq = 0;
  readonly #waiting = new Map<number, { resolve: (v: unknown) => void; reject: (e: Error) => void }>();

  constructor(post: (m: ToPage) => void) {
    this.#post = post;
  }

  /** A call of the page's: its answer (`port`: one the page handed with it, put in it as `port`). */
  call(op: string, args?: Record<string, unknown> | null): Promise<unknown> {
    const id = ++this.#seq;
    const promise = new Promise<unknown>((resolve, reject) => {
      const timer = setTimeout(() => {
        if (this.#waiting.delete(id)) reject(new Error(`${op}: the dashboard did not answer in ${PAGE_WAIT / 1000} s`));
      }, PAGE_WAIT);
      const settle =
        <T>(fn: (v: T) => void) =>
        (v: T) => {
          clearTimeout(timer);
          fn(v);
        };
      this.#waiting.set(id, { resolve: settle(resolve), reject: settle(reject) });
    });
    this.#post({ ag: MARK, id, op, args: args || {} });
    return promise;
  }

  /** Something told the page, not answered. */
  tell(op: string, args: Record<string, unknown>): void {
    this.#post({ ag: MARK, op, args });
  }

  /** The page's answer to one of its calls (`port`: a port it handed with it). Whether it was one waited for. */
  answered(m: FromPage, port?: unknown): boolean {
    const w = this.#waiting.get(Number(m.re));
    if (!w) return false;
    this.#waiting.delete(Number(m.re));
    if (!m.ok) w.reject(new Error(m.error || "refused"));
    else w.resolve(port ? { ...(m.value as Record<string, unknown>), port } : m.value);
    return true;
  }
}
