// What places/ offers the other parts (DESIGN.md, step 15, section 2: `Places`): the list's tree folded into the home
// (home/, step 15.4), the tasks and titles, a coordinator agent started over a node (agents/' agents.coordinator,
// step 15.6), what is in a place of the list for an agent (gateway/'s platform_ls, step 15.8).

type Row = Record<string, unknown>;

export interface Places {
  /** the agent layer's home (AgentAPI's `home_agents`) with the list's folders folded in: a new object (folders,
   * gatherer_folders, places; each coordinator agent's `over`; each group's `changed`) */
  join(home: Row): Row;
  /** how many changes of the folders have begun or ended: a home read whose count moved overlapped one */
  changes(): number;
  /** how many changes of groups the agent layer told of */
  changesTold(): number;
  /** {group: {tasks: [{id, name}], tasked: {item: task id}}} */
  tasks(): Record<string, { tasks: { id: number; name: string }[]; tasked: Record<string, number> }>;
  /** {group: the reader's title for it} */
  titles(): Record<string, string>;
  /** the coordinator agent over `node` ("all", "groups:<id>", "group:<name>" or a group's name, "folder:<id>"),
   * started if it has none -> its session, with the node it is over (`over`) */
  startCoordinator(node: string, cwd?: string | null, harness?: string | null): Promise<Row>;
  /** a session's row with the node its coordinator agent is over (`over`: null, its group's) */
  withOver(row: Row): Row;
  /** platform_ls: what is in one place of the list, as text an agent reads (an Error of the list's words for a place
   * not there) */
  treeText(actor: string, where?: string): Promise<string>;
}
