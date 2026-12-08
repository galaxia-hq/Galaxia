// A NEW AGENT'S LINE in a "+" menu: "Agent" -- what starts it, the mark of the harness picked beside it -- and, on the
// same line, two drop-downs: the harness it runs on (the default first: Settings -> General's) and the machine it runs
// its commands on (Settings -> Machines': This Mac first), each showing the one picked to begin with. Choosing "Agent"
// starts it on what they say. Drawn alike in the menu's popup page (popup/menu.tsx) and in place in a card (Menus.tsx).
// A line with no machine to pick (a coordinator agent's: it runs here) has the harness's drop-down alone; one with no
// harness to pick (step 27.3: an app's, opened on a machine) its own mark and the machine's drop-down alone.
// A machine with something wrong in reaching it says so beside its name, as in the executor picker (@galaxia/ui's
// ExecutorPicker); the platform says why, if it can't be used.
import type { ButtonHTMLAttributes } from "react";
import { useState } from "react";
import type { AgentPicked, AgentPicks } from "./card-wire";
import { NEW_GROUP, StartMore } from "./StartMore";

export function AgentLine({
  picks,
  text,
  note,
  button,
  go,
}: {
  picks: AgentPicks;
  text: string;
  note?: string | null;
  /** more for its button (the popup's: its tab stop, the pointer giving it the focus) */
  button?: ButtonHTMLAttributes<HTMLButtonElement>;
  go: (picked: AgentPicked) => void;
}) {
  const [harness, setHarness] = useState(picks.harness);
  const [machine, setMachine] = useState(picks.machine);
  const [more, setMore] = useState(false); // (step 35) its "…" form open
  const [group, setGroup] = useState(picks.group ?? "");
  const [newName, setNewName] = useState("");
  const picked = (): AgentPicked => ({
    harness,
    machine,
    ...(picks.group !== undefined && group !== picks.group
      ? { group, ...(group === NEW_GROUP ? { newGroup: newName.trim() } : {}) }
      : {}),
  });
  const mark = picks.harnesses.length
    ? (picks.harnesses.find((h) => h.value === harness) || picks.harnesses[0])?.html || ""
    : picks.mark || "";
  const one = !picks.harnesses.length || !picks.machines.length;
  // the avatar the new agent is given, the harness picked at its corner (as the list draws an actor); else its mark
  const face = picks.face ? (
    <span className="mk nx">
      <img src={picks.face} alt="" draggable="false" />
      <span className="nx-badge" dangerouslySetInnerHTML={{ __html: mark }} />
    </span>
  ) : (
    <span className="mk" style={{ display: "contents" }} dangerouslySetInnerHTML={{ __html: mark }} />
  );
  return (
    <div className={"agent-line" + (one ? " one-pick" : "")} role="group" aria-label={text}>
      <button type="button" role="menuitem" {...button} onClick={() => go(picked())}>
        {face}
        <span className="nm">{text}</span>
      </button>
      {picks.harnesses.length ? (
        <select
          className="pick harness-pick"
          aria-label={picks.harnessLabel || "Harness"}
          title="The harness it runs on"
          value={harness}
          onChange={(ev) => setHarness(ev.target.value)}
        >
          {picks.harnesses.map((h) => (
            <option key={h.value} value={h.value}>
              {h.label}
            </option>
          ))}
        </select>
      ) : null}
      {picks.machines.length ? (
        <select
          className="pick machine-pick"
          aria-label={picks.machineLabel || "Machine"}
          title={picks.machineTitle || "The machine it runs its commands on"}
          value={machine}
          onChange={(ev) => setMachine(ev.target.value)}
        >
          {picks.machines.map((m) => (
            <option key={m.value} value={m.value}>
              {m.trouble ? `${m.label} · ${m.trouble}` : m.label}
            </option>
          ))}
        </select>
      ) : null}
      {picks.groups?.length ? (
        <button
          type="button"
          className="more-pick"
          aria-label="More: its group"
          aria-expanded={more ? "true" : "false"}
          title="More: the group it starts in"
          onClick={() => setMore(!more)}
        >
          …
        </button>
      ) : null}
      {note ? <span className="at">{note}</span> : null}
      {more ? (
        <StartMore
          picks={picks}
          group={group}
          setGroup={setGroup}
          newName={newName}
          setNewName={setNewName}
          go={() => go(picked())}
        />
      ) : null}
    </div>
  );
}
