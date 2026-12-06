// A turn: the user's message, at the right, and under it the agent's -- as the switches on top of the conversation have
// them (shown.ts): its messages, its thinking, its commands among them in the order they came (TurnFiles.tsx) -- its last
// message whole (a click folds it to its first line), the steps before it each folded to a line, the latest few shown and
// the earlier behind a + (a − folds them again); its latest call while nothing followed it and its commands are not
// shown; the line under it while it runs, or how it stopped; what waits to reach the agent. A click on its message shows
// its files under it (a turn folded opened with them), again folds the files alone. Before the latest, its replies are
// shown or folded as "Collapse all" or "Expand all" last said, else as the setting "Chat's earlier turns" has them, the
// chevron at its message the other way.
import { plural } from "@galaxia/ui/format";
import { StrokeIcon } from "@galaxia/ui/Icon";
import { bashOutput, Bubble, envelopeOf, SentBubble } from "./Bubble";
import { useChat } from "./context";
import { Pending, seenKey, useGrowing, waiting } from "./Pending";
import { keepTurn } from "./pull";
import { drawn, LastCall, Reply } from "./Reply";
import { useShown } from "./shown";
import { foldsOf } from "./store";
import { CommandStep, stepsOf, TurnFiles, useTurnFiles, type Step } from "./TurnFiles";
import type { Reply as ReplyData, Stopped, Turn as TurnData } from "./types";
import { pickedOf, turnsOf } from "./view";
import { Todos } from "./Todos";
import { Finished, StoppedLine, Working } from "./Working";

/** The earlier messages shown before the latest of a turn's; more fold behind its +. */
const MINOR_SHOWN = 2;

/** Where a turn is in the conversation, as the turn list reads it for each. */
export interface TurnPlace {
  /** the latest turn, at work, and nothing opened after it */
  live: boolean;
  /** the latest turn, over, and the actor idle, finished or closed */
  done: boolean;
  /** the turns before this one fold, as the setting "Messages only" has them */
  folds: number;
  /** the session has opened turns since that ag has not stored: drawn after the turns */
  opened: boolean;
  /** when the turn at work began: when its message was sent (the view's `began`) */
  began: number | undefined;
  /** what the line under it says the actor does now */
  now: string;
  /** its calls failing, retried: since when (the view's) */
  failing: { at: number } | null;
  /** how it stopped short: its own, or -- the latest -- as the view has it before the harness's record says */
  stopped: Stopped | null;
}

export function Turn({ t, place }: { t: TurnData; place: TurnPlace }) {
  const { feed, host, folds } = useChat();
  const shown = useShown((s) => s.on);
  const turns = turnsOf(feed),
    last = turns.length - 1,
    latest = t.n === last;
  const { live, done } = place;
  const on = t.n === pickedOf(feed, turns);
  const info = feed.info;
  // its messages and its thinking, by their place in the turn (their ids keep it); those the switches show
  const all: [ReplyData, number][] = (t.replies || [])
    .map((r, i): [ReplyData, number] => [r, i])
    .filter(([r]) => drawn(r));
  const said = all.filter(([r]) => (r.kind === "thinking" ? shown.thoughts : shown.messages));
  // before the latest, its replies shown or folded -- as "Collapse all" or "Expand all" last said; else folded at first
  // under "Messages only" those before `folds`, shown under "Whole" -- the chevron at its message the other way, kept so
  // as the turns move on (flips), until it puts it back
  const earlier = !latest,
    atFirst = !earlier || (folds.all ? folds.all === "expanded" : t.n >= place.folds || feed.earlierTurns === "whole");
  // a turn another actor's or a coordinator agent's message started: never a turn of the user's -- none of its head's
  // controls (no count, files, click or fold), its message a thought's row; nothing folds it, so it is whole
  const env = envelopeOf(t.sender),
    byActor = !!env && (env.from === "actor" || env.from === "coordinator");
  const whole = byActor || (folds.flips.has(t.n) ? folds.flips.get(t.n)! : atFirst);
  // its files and commands: fetched once its files show, or its commands among its replies
  const filesOn = folds.filesShown.has(t.n);
  const cmdsOn = shown.commands && whole && (t.calls || 0) > 0;
  const got = useTurnFiles(feed, t.n, filesOn || cmdsOn);
  const d = got.d && got.d.turn === t.n ? got.d : null; // (the latest's, until fetched again for a turn come since)
  const cmds = cmdsOn ? (d ? d.commands : null) : shown.commands ? [] : null;
  // its steps in order; the last message whole, the steps before it folded behind its + but the latest few
  const steps = stepsOf(said, cmds);
  const lastText = steps.map((x) => ("r" in x ? x.r.kind : "")).lastIndexOf("text");
  const before = lastText < 0 ? steps : steps.slice(0, lastText),
    after = lastText < 0 ? [] : steps.slice(lastText + 1);
  const extra = before.length <= MINOR_SHOWN + 1 ? 0 : before.length - MINOR_SHOWN; // behind the +, or under the −
  const allShown = folds.opened.has(t.n) !== (folds.all === "expanded");
  const hidden = allShown ? 0 : extra;
  const extraCmds = before.slice(0, extra).filter((x) => "c" in x).length,
    extraSaid = extra - extraCmds;
  const extraWords =
    extraCmds && extraSaid
      ? `${plural(extraSaid, "earlier message")} and ${plural(extraCmds, "command")}`
      : extraCmds
        ? plural(extraCmds, "earlier command")
        : plural(extraSaid, "earlier message");
  // its latest call, while nothing readable followed it -- unless its commands show, it among them
  const lastCall = t.last && !(cmds && d && cmds.length >= (t.calls || 0)) ? t.last : null;
  const from = live ? (place.began ?? null) : null; // when it began: its message sent
  const flip = () => keepTurn(feed.key, t.n, () => foldsOf(feed.key).getState().flip(t.n, whole, atFirst));
  // a click on the user's message: its files shown under it, the turn opened with them if it is folded; again, the
  // files folded away alone
  const click = () =>
    keepTurn(feed.key, t.n, () => {
      const st = foldsOf(feed.key).getState();
      if (filesOn) return st.showFiles(t.n, false);
      st.showFiles(t.n, true);
      if (!whole) st.flip(t.n, whole, atFirst);
    });
  const clickTip = filesOn
    ? "Fold this turn's files"
    : whole
      ? "Show this turn's files"
      : "Show this turn's replies and files";
  const foldTip = whole ? "Fold this turn to your message" : "Show this turn's replies";
  const titled = (title: string | null) => `${title ? title + ". " : ""}${clickTip}`;
  // at the first message's end, how much the turn holds: what the agent said and thought (as Chat draws them), and its
  // calls (files.py's `calls`, as its commands list them)
  const held = all.length + (t.calls || 0);
  // what waits to reach the agent: at the latest turn's end, unless the session opened a turn since (drawn there)
  const waits = latest && !place.opened ? waiting(feed) : null;
  // the latest, drawn in the place of the turn opening it was a moment ago: growing in on from where that one was
  const grow = useGrowing(latest ? seenKey(feed, t.cid, t.text) : "");
  const step = (x: Step) =>
    "c" in x ? (
      <CommandStep key={`c${x.ci}`} c={x.c} ci={x.ci} n={t.n} running={feed.running && latest} />
    ) : (
      <Reply key={`r${x.i}`} r={x.r} i={x.i} n={t.n} />
    );
  return (
    <div
      className={
        "fl-turn" +
        (on ? " on" : "") +
        (whole ? "" : " folded") +
        (whole && earlier && !byActor && (!atFirst || folds.all === "expanded") ? " shown" : "") + // its message whole too
        (grow ? " fl-in" : "")
      }
      style={grow ?? undefined}
      id={`fl-turn-${t.n}`}
    >
      <div className={"fl-head" + (byActor ? " by-actor" : "")}>
        <Bubble
          text={t.text}
          kind={t.kind}
          sender={t.sender}
          title={byActor ? "" : titled(null)}
          button={!byActor}
          expanded={filesOn}
          onClick={byActor ? undefined : click}
          wrap={bashOutput(t)}
          end={
            <>
              {held && !byActor ? (
                <span
                  className="fl-count"
                  title={`${plural(all.length, "message")} from the agent, ${plural(t.calls || 0, "command")}`}
                >
                  {plural(held, "message")}
                </span>
              ) : null}
              {byActor ? null : (
                <span className="files-mark" aria-hidden="true">
                  <StrokeIcon d={host.icons.page} size={13} />
                </span>
              )}
            </>
          }
        />
        {earlier && !byActor ? (
          <span className="fl-btns">
            <button
              type="button"
              className="fl-fold-btn"
              aria-expanded={whole ? "true" : "false"}
              title={foldTip}
              aria-label={foldTip}
              onClick={flip}
            >
              <StrokeIcon d={host.icons.chevron} size={14} />
            </button>
          </span>
        ) : null}
      </div>
      {(t.more || []).map((m, i) => (
        <Bubble
          key={i}
          text={m.text}
          kind={m.kind}
          sender={m.sender}
          title={titled("Sent while the agent was working")}
          button
          expanded={filesOn}
          onClick={click}
        />
      ))}
      {filesOn ? <TurnFiles n={t.n} d={d} failed={got.failed} live={live} /> : null}
      {!whole ? null : (
        <>
          {before.length ? (
            <div className="fl-minor">
              {extra ? (
                <button
                  type="button"
                  className="fl-more"
                  aria-expanded={hidden ? "false" : "true"}
                  title={hidden ? "Show all earlier messages" : "Fold earlier messages"}
                  onClick={() => foldsOf(feed.key).getState().toggleOpened(t.n)}
                >
                  <span className="sg" aria-hidden="true">
                    {hidden ? "+" : "−"}
                  </span>
                  {extraWords}
                </button>
              ) : null}
              {before.slice(hidden).map(step)}
            </div>
          ) : null}
          {shown.messages ? (t.sent || []).map((m, i) => <SentBubble key={i} m={m} />) : null}
          {lastText < 0 ? null : (
            <Reply
              key={`m${(steps[lastText] as { i: number }).i}`}
              r={(steps[lastText] as { r: ReplyData }).r}
              i={(steps[lastText] as { i: number }).i}
              n={t.n}
              main
            />
          )}
          {after.length ? <div className="fl-minor">{after.map(step)}</div> : null}
          {cmdsOn && !d ? <div className="fl-minor fl-loading">Loading commands…</div> : null}
          {lastCall ? (
            <div className="fl-minor">
              <LastCall t={t} live={live} />
            </div>
          ) : null}
          {live ? (
            <Working
              last={place.failing ? place.failing.at : Math.max(info.last || 0, from || 0) || null}
              at={from}
              now={place.now}
              retrying={!!place.failing}
            />
          ) : (
            <StoppedLine
              t={place.stopped === (t.stopped ?? null) ? t : { ...t, stopped: place.stopped }}
              latest={latest}
            />
          )}
          {latest ? <Todos since={t.at} live={live} /> : null}
          {done ? <Finished t={t} /> : null}
          {waits ? <Pending w={waits} /> : null}
        </>
      )}
    </div>
  );
}
