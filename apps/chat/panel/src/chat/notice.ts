// AN APP'S OWN MESSAGE TO ITS AGENT, as Chat draws it: one the agent layer kept as the app's (a Sender of `from` "app",
// with the `kind` its manifest declares and the message's `fields`: protocol 1.10's [[messages]]) -- the executor's note
// of a background command's end, say. A notice, one quiet line: the app's mark and label, then its kind's `line` with
// each {field} filled from the message's fields as plain text -- never markdown or markup: the caller writes it as text,
// so a field cannot change how Chat draws -- opened, clicked, at its kind's `open` (an ag:// link, its {field}s filled
// as parts of a link). A kind the app does not declare, or none: the first line of the words the agent was given, read
// past who it is from where the app's [asked] says (as before 1.10).

/** One of an app's [[messages]], as the page lists its manifest. */
export interface MessageDef {
  kind: string;
  shape: string;
  line?: string;
  open?: string;
}

/** An app as the page said it: its label and mark, its [[messages]] and [asked]. */
export interface NoticeApp {
  name: string;
  label: string;
  /** its mark's URL (the platform's), if it has one */
  mark: string | null;
  messages?: MessageDef[] | null;
  asked?: { when?: string; pattern?: string; otherwise?: string } | null;
}

/** Who a message is from, an app's (the view's `sender`). */
export interface AppSender {
  id?: string | null;
  /** (an app's own note, kept with no sender of the agent layer's: its stream's label) */
  name?: string | null;
  kind?: string | null;
  fields?: Record<string, unknown> | null;
  /** (1.11) its words are the user's own, which the app carries */
  by_user?: boolean;
  text: string;
}

/** (1.11) An app's message as Chat draws it, by the shape its kind declares: "notice", one quiet line (`line`);
 * "yours", the user's own words it carries (`words`) as the user's message, `line` the source above them; "inline",
 * not drawn in the conversation at all (the app draws it where it belongs). */
export interface AppMessage extends Notice {
  shape: "notice" | "yours" | "inline";
  words: string;
}

/** A notice as Chat draws it: who it is from, its line, where a click on it goes (null: nowhere). */
export interface Notice {
  label: string;
  mark: string | null;
  line: string;
  open: string | null;
}

/** The most of a notice's line drawn, in characters. */
export const LINE_MOST = 300;
const FIELD = /\{([a-z_][a-z0-9_]*)\}/g;

/** A field's value as text: a string as it is, a number or a flag as written, none as nothing, anything else as JSON. */
function plain(v: unknown): string {
  if (v === null || v === undefined) return "";
  if (typeof v === "string") return v;
  if (typeof v === "number" || typeof v === "boolean") return String(v);
  try {
    return JSON.stringify(v) ?? "";
  } catch {
    return "";
  }
}

/** `template`'s {field}s filled from `fields` as plain text, on one line, at most LINE_MOST characters. */
export function filled(template: string, fields: Record<string, unknown> | null | undefined): string {
  const f = fields || {};
  const text = template
    .replace(FIELD, (_, k: string) => plain(Object.prototype.hasOwnProperty.call(f, k) ? f[k] : ""))
    .replace(/\s+/g, " ")
    .trim();
  return text.length > LINE_MOST ? text.slice(0, LINE_MOST - 1) + "…" : text;
}

/** `template`'s {field}s filled as parts of a link; null unless it is an ag:// link. */
export function linked(template: string, fields: Record<string, unknown> | null | undefined): string | null {
  if (!template) return null;
  const f = fields || {};
  const link = template.replace(FIELD, (_, k: string) =>
    encodeURIComponent(plain(Object.prototype.hasOwnProperty.call(f, k) ? f[k] : "")),
  );
  return link.startsWith("ag://") ? link : null;
}

/** The words a message of no declared kind shows: past who it is from where the app's [asked] reads them so, their
 * first line. */
function firstWords(app: NoticeApp | null, text: string): string {
  let words = text;
  const a = app?.asked;
  if (a && a.when && a.pattern && text.includes(a.when)) {
    try {
      const m = text.match(new RegExp(a.pattern));
      if (m && m[1]) words = m[1];
    } catch {
      /* a pattern that does not compile: the words as they are */
    }
  }
  return filled(words.trim().split("\n")[0] || "", null);
}

/** (1.11) An app's message as `apps` (the page's) declare its kind: its shape -- a kind it declares none of, a notice,
 * or the user's words where it says they are (`by_user`) -- and what each shape draws: a notice's line (its kind's,
 * else its words' first); a yours message's source line (its kind's, filled; none: just the app) and the user's words
 * (its `words` field, else the words the agent was given). Every {field} filled as plain text. */
export function appMessageOf(apps: readonly NoticeApp[], sender: AppSender): AppMessage {
  const app = apps.find((a) => a.name === sender.id) || null;
  const def = (app?.messages || []).find((m) => m.kind === sender.kind) || null;
  const shape =
    def?.shape === "yours" || def?.shape === "inline"
      ? def.shape
      : def
        ? "notice"
        : sender.by_user
          ? "yours"
          : "notice";
  const words =
    typeof sender.fields?.words === "string" && sender.fields.words.trim()
      ? sender.fields.words
      : String(sender.text || "");
  const filledLine = def?.line ? filled(def.line, sender.fields) : "";
  return {
    shape,
    label: app?.label || sender.name || sender.id || "An app",
    mark: app?.mark || null,
    line: shape === "notice" ? filledLine || firstWords(app, String(sender.text || "")) : filledLine,
    open: def?.open ? linked(def.open, sender.fields) : null,
    words,
  };
}

/** The notice an app's own message is, as `apps` (the page's) say: its kind's line, else its words' first line. */
export function noticeOf(apps: readonly NoticeApp[], sender: AppSender): Notice {
  const app = apps.find((a) => a.name === sender.id) || null;
  const def = (app?.messages || []).find((m) => m.kind === sender.kind && m.shape === "notice") || null;
  const line = def?.line ? filled(def.line, sender.fields) : "";
  return {
    label: app?.label || sender.id || "An app",
    mark: app?.mark || null,
    line: line || firstWords(app, String(sender.text || "")),
    open: def?.open ? linked(def.open, sender.fields) : null,
  };
}
