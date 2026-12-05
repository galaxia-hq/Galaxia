// A LIVE PAGE'S ERRORS in an agent's reply (@galaxia/ui's html-blocks.ts shows each under its page): beside each, "Ask to
// fix" -- on a click, the error sent to the agent as the user's own message, by its pane's message box's send (chat.ts's
// chatSend), so it is shown, and pending, as one typed there. Offered only where the pane can send (its chatSend the
// actor's: a pane with a message box). The page's words quoted, as what the page reported, never as the user's.
import type { LiveOptions, PageError } from "@galaxia/ui/html-blocks";
import { P } from "./link";

/** Whose reply a block is in: the actor's own, or a subagent's it started (shown under the actor's turn). */
export type Whose = "reply" | "subagent";

/** The most of a block's first line a message names it by. */
const START_CHARS = 80;

const kept = new Map<string, LiveOptions>();

/** What is done with the errors of the pages in `actor`'s replies -- one object for each, as Markdown's `live` asks. */
export function livePages(actor: string, whose: Whose = "reply"): LiveOptions {
  const k = `${whose}\u0000${actor}`;
  let o = kept.get(k);
  if (!o) {
    o = {
      onError: (err, block) =>
        canSend(actor)
          ? {
              label: "Ask to fix",
              title: "Send this error to the agent, as your message, for it to fix the page",
              done: "Asked",
              run: () => ask(actor, fixMessage(err, block.html, whose)),
            }
          : null,
    };
    kept.set(k, o);
  }
  return o;
}

const paneOf = (actor: string) =>
  P()
    .panes()
    .find((p) => P().paneKey(p) === actor) ?? null;

/** Whether the pane showing `actor` has a message box that sends to it. */
const canSend = (actor: string): boolean =>
  (paneOf(actor)?.chatSend as { draft?: unknown } | undefined)?.draft === actor;

function ask(actor: string, text: string): Promise<boolean> | false {
  const p = paneOf(actor);
  return p ? (p.chatSend(text) as Promise<boolean>) : false;
}

/** `s` as inline code, whatever backticks it holds. */
const inline = (s: string): string => (s.includes("`") ? "`` " + s + " ``" : "`" + s + "`");

/** The message "Ask to fix" sends: which page (its block's first line), the error the page reported, quoted. */
export function fixMessage(err: PageError, html: string, whose: Whose): string {
  const where = whose === "subagent" ? "your subagent's reply" : "your reply";
  const first = (html.split("\n").find((l) => l.trim()) || "").trim();
  const start = first.length > START_CHARS ? first.slice(0, START_CHARS - 1) + "…" : first;
  const at = err.kind === "error" && err.line ? ` (line ${err.line} of its block)` : "";
  return [
    `The HTML page in ${where} didn't work in Chat. The page reported this error${at}:`,
    "",
    "> " + err.message.replace(/\s*\n\s*/g, " "),
    "",
    ...(start ? [`Its block starts with ${inline(start)}.`] : []),
    "Please fix it.",
  ].join("\n");
}
