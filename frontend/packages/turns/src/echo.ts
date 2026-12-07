// A message an agent wrote twice: its words as a message, then the same words through the platform's chat_say, typed
// (knowledge's parts.py: a chat_say call, or one a Codex script makes, is the agent's message). Codex writes the note
// it means to send before the call that sends it, so Chat would show the words twice: once untyped, once with their
// type. The untyped copy is left out -- one message, the type the call gave it.
import { strip } from "./text.ts";
import type { Obj } from "./types.ts";

/** Before the typed message `text` is put in a turn's `replies`: the untyped message just before it (thinking between
 * them let be) left out where its words are the same. */
export function dropEcho(replies: Obj[], text: string): void {
  let k = replies.length - 1;
  while (k >= 0 && replies[k].kind === "thinking") k--;
  const was = k >= 0 ? replies[k] : null;
  if (was && was.kind === "text" && !was.message_type && strip(String(was.text ?? "")) === strip(text))
    replies.splice(k, 1);
}
