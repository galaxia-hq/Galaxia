// (Step 35) THE "…" FORM of a "+" line (list/AgentLine.tsx): what a start may be told besides its line's picks -- one
// form, its rows hidden where there is nothing to choose. Group: the group it starts in, its place's to begin with
// (marked "this folder's"), then every group by its title, "On its own" and "New group…" (a name box). Step 34(b) adds
// its rows here (Runs on, Its commands on).
import type { AgentPicks } from "./card-wire";

export const ALONE = "self:";
export const NEW_GROUP = "new:";

export function StartMore({
  picks,
  group,
  setGroup,
  newName,
  setNewName,
  go,
}: {
  picks: AgentPicks;
  group: string;
  setGroup: (g: string) => void;
  newName: string;
  setNewName: (n: string) => void;
  /** Start, with what the form says */
  go: () => void;
}) {
  const groups = picks.groups ?? [];
  return (
    <div className="start-more" role="group" aria-label="Start with">
      {groups.length ? (
        <label className="sm-row">
          <span className="sm-lbl">Group</span>
          <select
            className="pick group-pick"
            aria-label="Group"
            title="The group it starts in: the actors of a group share context"
            value={group}
            onChange={(ev) => setGroup(ev.target.value)}
          >
            {groups.map((g) => (
              <option key={g.value} value={g.value}>
                {g.value === picks.group ? `${g.label} (this folder's)` : g.label}
              </option>
            ))}
          </select>
        </label>
      ) : null}
      {group === NEW_GROUP ? (
        <label className="sm-row">
          <span className="sm-lbl">Name</span>
          <input
            className="sm-name"
            aria-label="The new group's name"
            placeholder="New group"
            value={newName}
            spellCheck={false}
            onChange={(ev) => setNewName(ev.target.value)}
            onKeyDown={(ev) => {
              if (ev.key === "Enter") {
                ev.preventDefault();
                go();
              }
            }}
          />
        </label>
      ) : null}
      <div className="sm-row sm-go">
        <button type="button" className="go" disabled={group === NEW_GROUP && !newName.trim()} onClick={go}>
          Start
        </button>
      </div>
    </div>
  );
}
