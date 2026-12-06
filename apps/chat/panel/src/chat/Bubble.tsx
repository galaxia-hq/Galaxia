// A user's message in a chat bubble, as the server gives it -- the user's words as their harness's rules read them (a
// command run with `!` as "! ls", a /name as "/greet Bob", a message sent mid-turn unwrapped): a command (its `kind`
// "user_command") in the terminal's type, as is one typed in this page's box ("!ls"), which the harness runs as one. A
// `!` command's bubble is a bash bubble: its `!` in bash mode's colour, and under it, once run, what it printed.
//
// A message between the actors of a gatherer -- who it is from, as the view says it (`sender`: the agent layer's record
// of its delivery; one of before, read from its envelope there) -- drawn as an agent's reply is, not as the user's band:
// its sender's avatar and name -- a coordinator agent's (in its hexagon), with the folder it is over -- over its words
// in markdown (never running a page's html: Markdown's own reply alone does); or the news of a watch, as a quiet line
// with the avatar of the actor it is about; long as they mostly are, folded to their first lines (.crew-fold; news,
// two) with a toggle to show the rest. (1.10) An app's own message (the executor's note of a command's end): a notice, one
// quiet line with the app's mark (notice.ts, by the kind its manifest declares), the words the agent was given under a
// toggle. A message an app wrote with its own block (a Browser's), as the app draws it (the host's appWords).
import { createContext, useContext, useLayoutEffect, useReducer, useRef, type MouseEvent, type ReactNode } from "react";
import { hlLines, outputHtml } from "@galaxia/ui/highlight";
import { firstLine } from "@galaxia/ui/format";
import { Markdown } from "@galaxia/ui/Markdown";
import { useChat } from "./context";
import { Html } from "./Hosted";
import type { Actor, ChatFeed, TurnsHost, Envelope, Sender, SentMessage, Turn } from "./types";

export const isBash = (text: string | null | undefined): boolean => !!text && /^\s*!/.test(text);

/** Who a message is from, as the view says it (its `sender`), as its bubble draws it; null: the user's own. */
export const envelopeOf = (sender: Sender | null | undefined): Envelope | null =>
  sender ? ({ ...sender, from: sender.from as Envelope["from"] } as Envelope) : null;

/** A bubble's classes after "fl-user": a bash bubble's, a message between actors' (drawn as an agent's message is),
 * a watch's news or an app's notice (quieter). */
export function bubbleClass(text: string, env: Envelope | null): string {
  if (isBash(text)) return " bash";
  return !env ? "" : env.from === "update" ? " crew update" : env.from === "app" ? " crew notice" : " crew msg";
}

/** A message's first line as its folded row shows it, less markdown's marks (Reply.tsx's). */
const firstOf = (text: string) => firstLine(String(text || "").replace(/`|\*\*|^#{1,6}\s+/gm, ""), 200);

/** A message between actors, drawn as an agent's message or thought is (Reply.tsx's): its dot marked, "Actor message:"
 * and its first line; opened, who it was from and to, then its words in markdown (no page of html run: an agent's own
 * reply alone runs them). */
export function ActorMessage({ text, from, to, title }: { text: string; from: string; to: string; title?: string }) {
  return (
    <details className="fl-reply actor-msg">
      <summary title={title || "Show or fold the message between actors"}>
        <span className="dot">●</span>
        <span className="lbl">Actor message:</span>
        <span className="first">{firstOf(text)}</span>
      </summary>
      <div className="msg-route">
        From <b>{from}</b> to <b>{to}</b>
      </div>
      <Markdown text={text} />
    </details>
  );
}

/** A command, coloured as the shell reads it (the old page's shellSpan). */
const ShellSpan = ({ text }: { text: string }) => (
  <span className="sh-t" dangerouslySetInnerHTML={{ __html: hlLines(text, "shell").join("\n") }} />
);

/** A message's words, in its bubble -- one from another actor (`env`), by who it is from; (1.11) the user's own words
 * an app carries (`yours`), as theirs. */
export function UserWords({
  text,
  kind,
  env,
  yours = null,
}: {
  text: string;
  kind?: string;
  env?: Envelope | null;
  yours?: Envelope | null;
}) {
  const { host } = useChat();
  if (yours) return <YoursWords env={yours} />;
  if (isBash(text))
    return (
      <span className="tx bang">
        <span className="bash-mark" aria-hidden="true">
          !
        </span>{" "}
        <ShellSpan text={String(text).trim().replace(/^!\s*/, "")} />
      </span>
    );
  if (env)
    return env.from === "app" ? (
      <NoticeWords env={env} />
    ) : env.from === "update" ? (
      <CrewWords env={env} />
    ) : (
      <Received env={env} />
    );
  const app = host.appWords(text);
  if (app) return <Html node={app} />;
  return <span className={"tx" + (kind === "user_command" ? " bang" : "")}>{text}</span>;
}

const COORDINATOR_NAME = "Coordinator agent";
const isCoordinator = (a: Actor) => a.role === "coordinator";

/** The actor a message names: the one whose id starts with `id` -- of the group shown, or, a coordinator agent's, of any
 * (one above groups is in a group of its own) -- or, a coordinator agent's from before they named theirs, its group's. */
function crewActor(feed: ChatFeed, host: TurnsHost, coordinator: boolean, id: string | null): Actor | null {
  const agents = host.actors(feed.gatherer);
  const named = (a: Actor) =>
    !!id &&
    (a.channel.startsWith(id) ||
      (a.session?.started_as ?? (a as { started_as?: string | null }).started_as ?? "").startsWith(id));
  if (coordinator) {
    const every = host.actors(null);
    return (
      (id ? every.find((a) => isCoordinator(a) && named(a)) : null) ??
      agents.find((a) => isCoordinator(a) && !a.over) ??
      null
    );
  }
  return agents.find(named) ?? null;
}
/** An actor's id as a label shows it: its first characters (messages name ids whole, for the actors to answer by). */
const crewId = (id: string | null | undefined) => String(id || "").slice(0, 8);
/** a coordinator agent's name, after the node its message says it is over (data.py's): "Figures coordinator" (a
 * folder's own name), "Everything coordinator"; one from before nodes, "Coordinator agent" */
const crewOverName = (over: string | null | undefined) =>
  !over ? COORDINATOR_NAME : `${over === "everything" ? "Everything" : over.split("/").pop()} coordinator`;
const crewName = (coordinator: boolean, a: Actor | null, env: Envelope) =>
  coordinator ? a?.name?.text || crewOverName(env.over) : a?.name?.text || env.name || `Actor ${crewId(env.id)}`;

/** A watch's news: a quiet line, the actor it is about small beside it, what it was asked and said folded under. */
function CrewWords({ env }: { env: Envelope }) {
  const { feed, host } = useChat();
  const a = crewActor(feed, host, false, env.id);
  return (
    <span className="tx crew">
      <Html node={host.crewFace(a)} />
      <span className="crew-body">
        <span className="crew-from">
          {`${crewName(false, a, env)} is done`}
          <span className="crew-how">{` · ${env.how}`}</span>
        </span>
        {env.text ? <CrewText text={env.text} /> : null}
      </span>
    </span>
  );
}

/** A message another actor or a coordinator agent sent the actor shown: an actor message, from its sender to it. */
function Received({ env }: { env: Envelope }) {
  const { feed, host } = useChat();
  const coordinator = env.from === "coordinator",
    a = crewActor(feed, host, coordinator, env.id);
  const me = feed.info?.name?.text || "this actor";
  return <ActorMessage text={env.text} from={crewName(coordinator, a, env)} to={me} />;
}

/** An app's message as notice.ts reads it: who it is from, as the view says it. */
export const appSenderOf = (env: Envelope) => ({
  id: env.id,
  name: env.name,
  kind: env.kind ?? null,
  fields: env.fields ?? null,
  by_user: env.by_user === true,
  text: env.text,
});

/** (1.11) A note an app gave the agent as it worked carrying the user's own words (Reply.tsx's AppNote): the user's own
 * bubble, as a message of theirs is drawn -- never a thought's or a notice's row. */
export function YoursBubble({ env, id }: { env: Envelope; id: string }) {
  return (
    <div className="fl-user" id={id}>
      <YoursWords env={env} />
    </div>
  );
}

/** (1.11) The user's own words an app carried (a kind of its [[messages]] of shape "yours"): drawn as the user's -- the
 * app's mark and label, its kind's source line (filled as text), linked where its kind opens one -- then the words,
 * as a message the app wrote was drawn by its [asked] (the page shim's appWords). */
function YoursWords({ env }: { env: Envelope }) {
  const { host } = useChat();
  const m = host.appMessage(appSenderOf(env));
  const from = `From ${m.label}${m.line ? ` · ${m.line}` : ""}`;
  return (
    <span className="tx app-said">
      <span className="app-from">
        {m.mark ? <img src={m.mark} alt="" draggable={false} /> : null}
        {m.open ? <a href={m.open}>{from}</a> : from}
      </span>
      <span className="app-words">{m.words}</span>
    </span>
  );
}

/** (1.10) An app's own message: one quiet line -- the app's mark and label, its kind's line (filled as text: React writes
 * it so, never as markup), a link where its kind opens one -- and under it, while its band is open, the words the agent
 * was given. */
function NoticeWords({ env }: { env: Envelope }) {
  const { host } = useChat();
  const n = host.appNotice({ id: env.id, kind: env.kind ?? null, fields: env.fields ?? null, text: env.text });
  return (
    <span className="tx crew notice">
      {n.mark ? (
        <img className="notice-mark" src={n.mark} alt="" draggable={false} />
      ) : (
        <span className="notice-mark none" aria-hidden="true" />
      )}
      <span className="crew-body">
        <span className="notice-line">
          <span className="crew-from">{n.label}</span>
          {" · "}
          {n.open ? <a href={n.open}>{n.line}</a> : n.line}
        </span>
        <CrewText text={env.text} />
      </span>
    </span>
  );
}

// A message between actors opened by its toggle, kept so by the actor shown and the message's words -- across draws, and
// once ag stores a message sent from its pending bubble; and whether its words run past its first lines, as measured
// where it is drawn and again when its width changes, so a draw has the toggle (.long) only then.
const crewOpen = new Set<string>(),
  crewLong = new Map<string, boolean>();
const crewKey = (feed: ChatFeed, text: string) => `${feed.key}\u0000${text.length}\u0000${text.slice(0, 200)}`;

/** A folded message's box (a band, or a sent message): its classes, its toggle, and what its words' size says. */
function useCrewFold(k: string) {
  const [, redraw] = useReducer((n: number) => n + 1, 0);
  const open = crewOpen.has(k);
  return {
    cls: " crew-fold" + (crewLong.get(k) || open ? " long" : "") + (open ? " open" : ""),
    open,
    toggle: () => {
      if (crewOpen.has(k)) crewOpen.delete(k);
      else crewOpen.add(k);
      redraw();
    },
    measured: (long: boolean) => {
      if (crewLong.get(k) === long) return;
      if (crewLong.size > 500) crewLong.clear();
      crewLong.set(k, long);
      redraw();
    },
  };
}

// Each message's words, watched for their size while drawn: a folded one's longer than its lines or not.
const said = new WeakMap<Element, (long: boolean) => void>();
let sizes: ResizeObserver | null = null;
function watchSize(t: Element, measured: (long: boolean) => void): () => void {
  if (typeof ResizeObserver === "undefined") return () => {};
  sizes ??= new ResizeObserver((seen) => {
    for (const { target } of seen) {
      const box = target.isConnected && target.closest(".crew-fold");
      if (!box || box.classList.contains("open")) continue;
      said.get(target)?.(target.scrollHeight > target.clientHeight + 1);
    }
  });
  said.set(t, measured);
  sizes.observe(t);
  return () => {
    sizes?.unobserve(t);
    said.delete(t);
  };
}

/** What a folded message's box makes of its words' size (useCrewFold's `measured`), for the words in it. */
const Measured = createContext<((long: boolean) => void) | null>(null);

function CrewText({ text }: { text: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const measured = useContext(Measured),
    latest = useRef(measured);
  useLayoutEffect(() => {
    latest.current = measured;
  });
  useLayoutEffect(() => (ref.current ? watchSize(ref.current, (long) => latest.current?.(long)) : undefined), []);
  return (
    <span ref={ref} className="crew-text">
      {text}
    </span>
  );
}

function CrewMore({ open, toggle, notice = false }: { open: boolean; toggle: () => void; notice?: boolean }) {
  return (
    <button
      type="button"
      className="crew-more"
      aria-expanded={open ? "true" : "false"}
      title={
        notice
          ? open
            ? "Hide the words the agent was given"
            : "Show the words the agent was given"
          : open
            ? "Fold the message to its first lines"
            : "Show the whole message"
      }
      onClick={toggle}
    >
      {notice ? (open ? "Hide the message" : "Show the message") : open ? "Show less" : "Show all"}
    </button>
  );
}

export interface BubbleProps {
  text: string;
  kind?: string;
  /** who it is from, another actor's message or a watch's news (the view's `sender`); none: the user's own */
  sender?: Sender | null;
  /** written while the turn worked, and given to the agent in it: stacked on the turn's message */
  joined?: boolean;
  title: string;
  /** a button (a turn's message before the latest: a click shows or folds its replies), its state; else a div */
  button?: boolean;
  expanded?: boolean;
  onClick?: (ev: MouseEvent) => void;
  /** after the words: the turn's count and chevron */
  end?: ReactNode;
  /** the bubble put in what goes round it: a bash bubble's output */
  wrap?: (bubble: ReactNode) => ReactNode;
}

/** A click on a message drawn with words of its own to click (a link, a code block's buttons) -- another agent's, an
 * app's notice -- unless it was on one of those: a turn's message before the latest is no button then (a button holds
 * no link), but a box that takes clicks and keys as one. */
const ownClick = (onClick?: (ev: MouseEvent) => void) =>
  onClick &&
  ((ev: MouseEvent) => {
    if (!(ev.target instanceof Element && ev.target.closest("a, button, pre, summary, input, textarea"))) onClick(ev);
  });

/** A message in its bubble; a message between actors, or a watch's news, in a band with its toggle under the bubble,
 * which a button (a turn's message) cannot hold. */
export function Bubble({
  text,
  kind,
  sender,
  joined = false,
  title,
  button = false,
  expanded,
  onClick,
  end,
  wrap,
}: BubbleProps) {
  const { feed, host } = useChat();
  const sent = envelopeOf(sender);
  // (1.11) an app's message carrying the user's own words: the user's, drawn as theirs -- its source above them
  const yours = sent?.from === "app" && host.appMessage(appSenderOf(sent)).shape === "yours" ? sent : null;
  const env = yours ? null : sent;
  const banded = !!env && !!env.text && (env.from === "update" || env.from === "app"); // (an actor message: no band)
  const cls = "fl-user" + (joined && !banded ? " joined" : "") + bubbleClass(text, env);
  const own = !!env && env.from !== "update"; // its words hold what can be clicked: a box, not a button
  const clicked = own ? ownClick(onClick) : onClick;
  const words = (
    <>
      <UserWords text={text} kind={kind} env={env} yours={yours} />
      {end}
    </>
  );
  const bubble =
    button && !own ? (
      <button type="button" className={cls} aria-expanded={expanded ? "true" : "false"} title={title} onClick={onClick}>
        {words}
      </button>
    ) : button ? (
      <div
        className={cls}
        role="button"
        tabIndex={0}
        aria-expanded={expanded ? "true" : "false"}
        title={title}
        onClick={clicked}
        onKeyDown={(ev) => {
          if ((ev.key === "Enter" || ev.key === " ") && ev.target === ev.currentTarget && onClick) {
            ev.preventDefault();
            onClick(ev as unknown as MouseEvent);
          }
        }}
      >
        {words}
      </div>
    ) : (
      <div className={cls} title={title} onClick={clicked}>
        {words}
      </div>
    );
  const inner = wrap ? wrap(bubble) : bubble;
  if (!banded) return inner;
  return (
    <CrewBand k={crewKey(feed, env.text)} update={env.from === "update"} notice={env.from === "app"} joined={joined}>
      {inner}
    </CrewBand>
  );
}

function CrewBand({
  k,
  update,
  notice = false,
  joined,
  children,
}: {
  k: string;
  update: boolean;
  /** an app's notice: its words the agent was given hidden till opened, its toggle always there */
  notice?: boolean;
  joined: boolean;
  children: ReactNode;
}) {
  const fold = useCrewFold(k);
  return (
    <div
      className={
        "fl-crew" + (update ? " update" : "") + (notice ? " notice long" : "") + (joined ? " joined" : "") + fold.cls
      }
    >
      <Measured value={notice ? null : fold.measured}>{children}</Measured>
      <CrewMore open={fold.open} toggle={fold.toggle} notice={notice} />
    </div>
  );
}

/** A turn's first bubble; a command the user ran with `!` in a bash bubble: the command at its top, and under a rule
 * what it printed (files.py's `output`: stdout, then stderr) -- "no output" for none. */
export function bashOutput(t: Turn) {
  if (!isBash(t.text) || t.output === undefined || t.output === null) return undefined;
  const output = t.output;
  const html = output ? outputHtml(output, String(t.text).replace(/^\s*!\s*/, "")) : "no output";
  return function BashBubble(bubble: ReactNode) {
    return (
      <div className="fl-bash">
        {bubble}
        <pre
          className={"fl-bash-out" + (output ? "" : " none")}
          title="Output"
          dangerouslySetInnerHTML={{ __html: html }}
        />
      </div>
    );
  };
}

/** A message the actor sent another (files.py's `sent`: `galaxia actors send`, or a new actor started with it), in its
 * turn: with its receiver's avatar and name. */
export function SentBubble({ m }: { m: SentMessage }) {
  const { feed, host } = useChat();
  const crew = crewActor(feed, host, true, String(m.to || "")),
    coordinator = (!!crew && crew.channel.startsWith(String(m.to || "-"))) || m.to_name === COORDINATOR_NAME,
    to = coordinator ? crew : crewActor(feed, host, false, String(m.to || ""));
  const who = coordinator
    ? to?.name?.text || (m.to_name && m.to_name !== COORDINATOR_NAME ? m.to_name : "the coordinator agent")
    : to?.name?.text || m.to_name || `actor ${crewId(m.to)}`;
  const me = feed.info?.name?.text || "this actor";
  return (
    <ActorMessage
      text={m.text}
      from={me}
      to={m.kind === "new" ? `${who} (a new actor, started with it)` : who}
      title={m.kind === "new" ? "A new actor, started with this message" : "Sent with `galaxia actors send`"}
    />
  );
}
