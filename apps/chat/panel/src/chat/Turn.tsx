// A turn: the user's message, at the right, and under it the agent's -- as the switches on top of the conversation have
// them (shown.ts): its messages, its thinking, its commands among them in the order they came (TurnFiles.tsx) -- its last
// message whole (a click folds it to its first line), the steps before it each folded to a line, the latest few shown and
// the earlier behind a + (a − folds them again); its latest call while nothing followed it and its commands are not
// shown; the line under it while it runs, or how it stopped; what waits to reach the agent. At its message's right, while
// the pointer is on it, its files button: what its files hold, a click showing them in the panel at the left (a turn
// folded opened with them), again closing the panel alone. Before the latest, its replies are shown or folded as
// "Collapse all" or "Expand all" last said, else as the setting "Chat's earlier turns" has them -- a click on its message
// the other way. A turn a message not the user's started (another agent's, an app's notice, a watch's news): at its head,
// where the user's message goes, a line saying who started it -- folded, that line alone -- and the message itself its
// first row, as another's message given as a turn ran is (Reply.tsx's RECEIVED), shown or left out by its switch. The
// agent's persistent messages (laid.ts) are whole where they came, in its place of "its last message"; folded with their
// turn.
import { Fragment, useState } from "react";
import { plural } from "@galaxia/ui/format";
import { appSenderOf, bashOutput, Bubble, envelopeOf, SentBubble } from "./Bubble";
import { useChat } from "./context";
import { Pending, seenKey, useGrowing, waiting } from "./Pending";
import { laid } from "./laid";
import { keepTurn } from "./pull";
import { drawn, fromOther, LastCall, RECEIVED, Reply } from "./Reply";
import { cmdKind, msgKind, senderShown, useShown } from "./shown";
import { foldsOf } from "./store";
import { CommandStep, FilesButton, stepsOf, useTurnFiles, type Step } from "./TurnFiles";
import type { Reply as ReplyData, Stopped, Turn as TurnData } from "./types";
import { pickedOf, turnsOf } from "./view";
import { Todos } from "./Todos";
import { Finished, StoppedLine, Working } from "./Working";

/** The earlier messages shown before the latest of a turn's; more fold behind its +. */
const MINOR_SHOWN = 2;
/** The message a turn not the user's began with, as its first row: its index among the turn's replies, before them all. */
const STARTER = -1;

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
  const { feed, folds, host } = useChat();
  const shown = useShown((s) => s.on),
    hiddenCmds = useShown((s) => s.hiddenCmds),
    hiddenMsgs = useShown((s) => s.hiddenMsgs);
  // a message from another agent, or an app's or a watch's notice: left out while its switch is off
  const given = (s: TurnData["sender"]) => {
    const k = senderShown(s);
    return k === null || shown[k];
  };
  const turns = turnsOf(feed),
    last = turns.length - 1,
    latest = t.n === last;
  const { live, done } = place;
  const on = t.n === pickedOf(feed, turns);
  const info = feed.info;
  // its messages and its thinking, by their place in the turn (their ids keep it); those the switches show -- a
  // subagent's report, another session's message and a subagent started, with other agents'
  // (step 30) an app's note as it worked, or a message not the user's given as it ran (another agent's, a notice): by
  // its sender's switch; an app's its kind says the app draws in place, none
  const inline = (r: ReplyData) =>
    fromOther(r) && r.sender?.from === "app" && host.appMessage(appSenderOf(envelopeOf(r.sender)!)).shape === "inline";
  // a turn a message not the user's started -- another actor's or a coordinator agent's, an app's notice, a watch's news
  // (an app carrying the user's own words aside: theirs): at its head who started it (Bubble.tsx's StartedBy), folded as
  // the user's, a click on it showing or folding it; the message its first row, as one given as it ran
  const env = envelopeOf(t.sender),
    other = !!env && !(env.from === "app" && host.appMessage(appSenderOf(env)).shape === "yours");
  const starter: [ReplyData, number][] = other ? [[{ kind: RECEIVED, sender: t.sender!, after: 0 }, STARTER]] : [];
  const all: [ReplyData, number][] = [
    ...starter,
    ...(t.replies || []).map((r, i): [ReplyData, number] => [r, i]),
  ].filter(([r]) => drawn(r) && !inline(r));
  const said = all.filter(([r]) =>
    fromOther(r)
      ? given(r.sender)
      : r.kind === "thinking"
        ? shown.thoughts
        : r.kind === "text"
          ? shown.messages && !hiddenMsgs.has(msgKind(r)) // (its type's: persistent, a progress update, untyped)
          : shown.agents,
  );
  // before the latest, its replies shown or folded -- as "Collapse all" or "Expand all" last said; else folded at first
  // under "Messages only" those before `folds`, shown under "Whole" -- the chevron at its message the other way, kept so
  // as the turns move on (flips), until it puts it back
  const earlier = !latest,
    atFirst = !earlier || (folds.all ? folds.all === "expanded" : t.n >= place.folds || feed.earlierTurns === "whole");
  const whole = folds.flips.has(t.n) ? folds.flips.get(t.n)! : atFirst;
  // its files shown in the panel at the left (ChatMain.tsx draws it); its commands, fetched once shown among its replies
  const filesOn = folds.filesAt === t.n;
  const cmdsOn = shown.commands && whole && (t.calls || 0) > 0;
  const got = useTurnFiles(feed, t.n, cmdsOn);
  const d = got.d && got.d.turn === t.n ? got.d : null; // (the latest's, until fetched again for a turn come since)
  const cmds = cmdsOn ? (d ? d.commands : null) : shown.commands ? [] : null;
  // its steps in order, laid out (laid.ts): its persistent messages whole where they came (it gave none: its last
  // message), the steps before each folded behind a + but the latest few
  const steps = stepsOf(said, cmds, (c) => !hiddenCmds.has(cmdKind(c)));
  const lay = laid(steps);
  const allShown = folds.opened.has(t.n) !== (folds.all === "expanded");
  // its latest call, while nothing readable followed it -- unless its commands show, it among them
  const lastCall =
    t.last && !(cmds && d && cmds.length >= (t.calls || 0)) && !(shown.commands && hiddenCmds.has(cmdKind(t.last)))
      ? t.last
      : null;
  // its head always drawn, whatever the switches: the user's message, or who started it (the switches leave out messages
  // not the user's among its rows alone -- the one it began with too)
  const more = (t.more || []).filter((m) => given(m.sender));
  const from = live ? (place.began ?? null) : null; // when it began: its message sent
  // its files button, at its message's right while the pointer is on it (or its files show): their summary -- fetched
  // the first time the pointer comes -- and a click showing them in the panel at the left, the turn opened with them
  // if it is folded; again, the panel closed alone
  const [near, setNear] = useState(false);
  const files = useTurnFiles(feed, t.n, near || filesOn).d;
  // a click on its message, before the latest: the turn shown whole, or folded to its message -- kept so, until the setting
  // or "Collapse all"/"Expand all" puts every turn back
  const flip = () => keepTurn(feed.key, t.n, () => foldsOf(feed.key).getState().flip(t.n, whole, atFirst));
  const openFiles = () =>
    keepTurn(feed.key, t.n, () => {
      const st = foldsOf(feed.key).getState();
      if (filesOn) return st.showFiles(t.n, false);
      st.showFiles(t.n, true);
      if (!whole) st.flip(t.n, whole, atFirst);
    });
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
  // a message shown whole; the steps before it, each folded to a line, the earlier behind a + (a − folds them again)
  const whole1 = (x: Step) => ("r" in x ? <Reply key={`m${x.i}`} r={x.r} i={x.i} n={t.n} main /> : step(x));
  const minor = (run: Step[]) => {
    if (!run.length) return null;
    const extra = run.length <= MINOR_SHOWN + 1 ? 0 : run.length - MINOR_SHOWN; // behind the +, or under the −
    const hidden = allShown ? 0 : extra;
    const extraCmds = run.slice(0, extra).filter((x) => "c" in x).length,
      extraSaid = extra - extraCmds;
    const extraWords =
      extraCmds && extraSaid
        ? `${plural(extraSaid, "earlier message")} and ${plural(extraCmds, "command")}`
        : extraCmds
          ? plural(extraCmds, "earlier command")
          : plural(extraSaid, "earlier message");
    return (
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
        {run.slice(hidden).map(step)}
      </div>
    );
  };
  const sent = shown.agents ? (t.sent || []).map((m, i) => <SentBubble key={i} m={m} />) : null;
  return (
    <div
      className={
        "fl-turn" +
        (on ? " on" : "") +
        (whole ? "" : " folded") +
        (whole && earlier && (!atFirst || folds.all === "expanded") ? " shown" : "") + // its message whole too
        (grow ? " fl-in" : "")
      }
      style={grow ?? undefined}
      id={`fl-turn-${t.n}`}
      data-files={filesOn ? "" : undefined}
    >
      <div
        className={"fl-head" + (other ? " by-other" : "")}
        onPointerEnter={() => setNear(true)}
        onFocus={() => setNear(true)}
      >
        <Bubble
          text={t.text}
          kind={t.kind}
          sender={t.sender}
          head
          title={!earlier ? "" : !whole ? "Show this turn" : other ? "Fold this turn" : "Fold this turn to its message"}
          button={earlier}
          expanded={whole}
          onClick={earlier ? flip : undefined}
          wrap={bashOutput(t)}
        />
        <span className="fl-btns">
          <FilesButton d={files && files.turn === t.n ? files : null} on={filesOn} open={openFiles} />
        </span>
      </div>
      {more.map((m, i) => (
        <Bubble key={i} text={m.text} kind={m.kind} sender={m.sender} title="Sent while the agent was working" />
      ))}
      {!whole ? null : (
        <>
          {lay.runs.map((run, k) => (
            <Fragment key={`run${k}`}>
              {minor(run.minor)}
              {k === lay.runs.length - 1 ? sent : null}
              {run.main ? whole1(run.main) : null}
            </Fragment>
          ))}
          {lay.runs.length ? null : sent}
          {lay.after.length ? <div className="fl-minor">{lay.after.map(step)}</div> : null}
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
