// A MACHINE'S TROUBLE (DESIGN.md, Step 25, 1, "Trouble"): under a machine that is down, what failed -- its cause in
// plain words where the machines service knows it, how its last try ended, what its reach wrote then -- when it is
// tried next, "Try again" (machines.retry: now) and "Diagnose" (a new actor on its own handed it: store.ts's diagnose).
import { nextSaid } from "./model";
import { diagnose, retry, useMachines } from "./store";
import type { Machine } from "./types";

export function Trouble({ m }: { m: Machine }) {
  const { retrying, diagnosing } = useMachines();
  const trying = retrying.includes(m.name);
  const next = trying ? "Trying again now…" : nextSaid(m);
  return (
    <div className="mc-trouble" role="group" aria-label={`What failed on ${m.name}`}>
      {m.hint ? <div className="mc-hint">{m.hint}</div> : null}
      {m.why ? <div className="mc-facts mc-why">{m.why}</div> : null}
      {m.said ? (
        <pre className="mc-wrote" aria-label="What its reach wrote">
          {m.said}
        </pre>
      ) : null}
      <div className="mc-trouble-acts">
        {next ? <span className="mc-next">{next}</span> : null}
        <button type="button" className="mc-btn" disabled={trying} onClick={() => void retry(m.name)}>
          Try again
        </button>
        <button
          type="button"
          className="mc-btn"
          disabled={diagnosing !== null}
          title="Start an agent on its own to find what's wrong and fix it"
          onClick={() => void diagnose(m.name)}
        >
          {diagnosing === m.name ? "Starting…" : "Diagnose"}
        </button>
      </div>
    </div>
  );
}
