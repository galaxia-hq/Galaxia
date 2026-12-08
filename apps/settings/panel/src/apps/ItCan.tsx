// WHAT AN APP MAY DO, and what agents get of it, as the install and update dialogs (and an agent's request to install
// one) say it before anything is done: what it may do on this computer -- its own process, each capability it asks,
// what it runs on a schedule -- what it adds to the shared screen (1.4: its contributions, Adds.tsx), then its tools
// and what they cost an agent, who gets them, what it needs. A component of its own, the install view's list of what
// the user consents to.
import { Adds } from "./Adds";
import { said } from "./said";
import { Tokens } from "./Parts";
import type { CatalogApp } from "./types";

export function ItCan({ app: a }: { app: CatalogApp }) {
  const who =
    a.access === "all"
      ? "Every agent, when it next starts"
      : a.access === "group"
        ? "Every agent of the group, when it next starts"
        : "Only the agents in its task, when they next start";
  return (
    <>
      <h3>It can</h3>
      <ul>
        {said.can(a).map((c) => (
          <li key={c}>{c}</li>
        ))}
        {(a.schedules || []).map((s) => (
          <li key={s}>{`Runs ${s}`}</li>
        ))}
      </ul>
      <Adds app={a} />
      <h3>Agents get</h3>
      <ul>
        <li>
          {`${said.count((a.tools || []).length, "tool")}, `}
          <Tokens n={a.tokens || 0} tail="per agent" />
        </li>
        <li>{who}</li>
        {a.needs ? <li>{`Needs: ${a.needs}`}</li> : null}
      </ul>
    </>
  );
}
