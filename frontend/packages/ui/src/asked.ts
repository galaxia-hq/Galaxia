// What is read of an app's actor and of a message an app wrote -- the page's (its features/apps/asked.ts names this) and
// first party panels' (Notifications' words) -- worked out apart: the app and instance an actor's role names, and which
// app wrote a message and what it says in it (the manifest's [asked]).

/** An app as its manifest says (the apps' host's), as far as these read it. */
export interface AskingApp {
  name: string;
  label: string;
  /** it has a mark of its own (the manifest's `mark`) */
  mark?: unknown;
  /** how a message it writes is known and shown: it holds `when`; `pattern`'s groups are the user's words, where in
   * the app it came from (a Notes page's title), what in the app it is about (a Notes line); `otherwise`, said when the
   * pattern does not match */
  asked?: { when?: string; pattern?: string; otherwise?: string } | null;
  /** (step 30) the messages it says it sends (its [[messages]]): each kind's shape and line */
  messages?: readonly { kind: string; shape?: string; line?: string; by_user?: boolean }[];
}
/** (step 30) Who the record says a message is from (the agent layer's Sender: the home's `last_user_by`), as far as
 * these read it: an app's (`from` "app"), its `id` the app's name, its `kind` of its [[messages]], `fields` its data,
 * `by_user` its words the user's own. */
export interface SaidBy {
  from: string;
  id?: string | null;
  kind?: string | null;
  fields?: { readonly [key: string]: unknown } | null;
  by_user?: boolean;
  text?: string;
}

/** The app and instance an actor's session's role names (app_agents.py): {"app": name, "key": instance}, or the
 * app's own older form, {"<name>": key}; null for an actor of none. */
export function roleOf(raw: string | null | undefined): { app: string; key: string } | null {
  if (!raw || raw[0] !== "{") return null;
  try {
    const r = JSON.parse(raw);
    if (r && typeof r.app === "string" && typeof r.key === "string") return { app: r.app, key: r.key };
    const ks = r ? Object.keys(r) : [];
    return ks.length === 1 && typeof r[ks[0]] === "string" ? { app: ks[0], key: r[ks[0]] } : null;
  } catch {
    return null;
  }
}

/** The app of `apps` that wrote a message (one holding its [asked] `when`), and its `pattern`'s match: {app, m}; null
 * for any other message. */
export function wroteIn<A extends AskingApp>(
  apps: readonly A[],
  text: unknown,
): { app: A; m: RegExpMatchArray | null } | null {
  if (typeof text !== "string") return null;
  for (const app of apps) {
    const a = app.asked;
    if (!a || !a.when || !text.includes(a.when)) continue;
    let m: RegExpMatchArray | null;
    try {
      m = a.pattern ? text.match(new RegExp(a.pattern)) : null;
    } catch {
      continue;
    }
    return { app, m };
  }
  return null;
}

/** What in an app such a message is about (its pattern's third group: a Notes line): {app, item}; null for none. */
export function askedOfIn(apps: readonly AskingApp[], text: unknown): { app: string; item: string } | null {
  const got = wroteIn(apps, text),
    m = got && got.m;
  return got && m && m[3] ? { app: got.app.name, item: m[3] } : null;
}

/** What an actor was asked, as the list shows it: in a message an app wrote (its [asked] `when`), the first group of
 * its `pattern`, else its `otherwise`; any other message as it is. */
export function askedIn(apps: readonly AskingApp[], text: string | null | undefined): string | null | undefined {
  const got = text ? wroteIn(apps, text) : null;
  if (!got) return text;
  return (got.m && got.m[1]) || (got.app.asked && got.app.asked.otherwise) || text;
}
/** (step 30) What an actor was asked, as the list shows it, where the record says an app sent the message (`by`, the
 * home's `last_user_by`): the user's own words it carries (a by_user message's `words` field; none, as [asked] reads
 * them), or the app's own message, "<its label>: <its kind's line>" -- each {field} filled from its fields as plain
 * text; no line, the words' first line; null: not an app's (read as before: askedIn). */
export function askedByApp(apps: readonly AskingApp[], text: string | null | undefined, by: SaidBy | null | undefined) {
  if (!by || by.from !== "app") return null;
  const fields = by.fields || {},
    words = typeof fields.words === "string" ? fields.words : null;
  if (by.by_user) return words || askedIn(apps, text) || null;
  const app = apps.find((a) => a.name === by.id),
    kind = app && (app.messages || []).find((m) => m.kind === by.kind);
  const line = kind && kind.line ? kind.line.replace(/\{(\w+)\}/g, (_, k: string) => plain(fields[k])) : "";
  const first = String(text || "")
    .trim()
    .split("\n")[0];
  return `${(app && app.label) || by.id || "An app"}: ${line.trim() || first}`;
}
/** A field's value as a line shows it: its text, a number's digits; anything else nothing. */
const plain = (v: unknown): string => (typeof v === "string" ? v : typeof v === "number" ? String(v) : "");
/** (step 30) What in an app a message is about, where the record says the app sent it with the user's words (its
 * `item` field: a Notes line's id, several lines' ids ", " between): {app, item}; null for none. */
export function askedOfBy(by: SaidBy | null | undefined): { app: string; item: string } | null {
  const item = by && by.from === "app" && by.by_user && by.fields ? by.fields.item : null;
  return by && typeof by.id === "string" && typeof item === "string" && item ? { app: by.id, item } : null;
}
/** What an actor was asked, as the list shows it: by the record where it says an app sent it (askedByApp), else as
 * the message's words say (askedIn: [asked], a message stored before such records). */
export const askedFrom = (apps: readonly AskingApp[], text: string | null | undefined, by?: SaidBy | null) =>
  askedByApp(apps, text, by) ?? askedIn(apps, text);
/** What in an app a message is about: by the record (askedOfBy), else as its words say (askedOfIn). */
export const askedOfFrom = (apps: readonly AskingApp[], text: unknown, by?: SaidBy | null) =>
  askedOfBy(by) ?? askedOfIn(apps, text);
