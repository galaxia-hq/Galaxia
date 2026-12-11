// The conversation's box (.fl-talk): the turns, kept where the reader left it and following its end as it grows
// (Turns.tsx, react-virtuoso's list). Before a turn starts, show the actor waving hello in a box of its own.
import { useLayoutEffect, useRef, type RefObject } from "react";
import { useChat } from "./context";
import { followEnd, keepEnd, placeAt, unfollow } from "./follow";
import { Hello } from "./Hello";
import { Turns } from "./Turns";
import { openingOf, turnsOf } from "./view";

export function Talk({ ref, interrupting }: { ref: RefObject<HTMLDivElement | null>; interrupting: boolean }) {
  const { feed } = useChat();
  return turnsOf(feed).length || openingOf(feed) ? (
    <Turns talkRef={ref} interrupting={interrupting} />
  ) : (
    <Before talkRef={ref} />
  );
}

/** Before the first turn opens. */
function Before({ talkRef }: { talkRef: RefObject<HTMLDivElement | null> }) {
  const { feed } = useChat();
  const key = feed.key;
  useLayoutEffect(() => {
    const n = talkRef.current;
    if (!n) return;
    followEnd(n, key);
    return () => unfollow(n);
  }, [talkRef, key]);
  // what it holds grown (the turn opened, the line under it) as the stream says: still at its end, if it was
  useLayoutEffect(() => {
    if (talkRef.current) keepEnd(talkRef.current);
  });
  // a message sent from here: shown at the end, wherever the reader was
  const sent = feed.mine.length,
    before = useRef(sent);
  useLayoutEffect(() => {
    const n = talkRef.current;
    if (n && sent > before.current) {
      n.scrollTop = n.scrollHeight;
      placeAt(n, { end: true });
    }
    before.current = sent;
  }, [talkRef, sent]);
  return (
    <div ref={talkRef} className="fl-talk hi">
      <Hello />
    </div>
  );
}
