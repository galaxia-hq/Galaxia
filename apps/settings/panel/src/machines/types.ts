// What Settings' Machines reads (store.ts): the machines the home reaches (machines.list, the public call), what is
// known of each (machines.details) and the adds and removes under way (machines.jobs) -- the system tier's, the
// machines service's own work (galaxia/core/machines/jobs.py), passed through by the platform.

/** The home's own machine: never listed by the machines service. */
export const LOCAL = "local";

/** A machine as machines.list says it: the home first -- its `label` what the home calls it (the name it was started as
 * on another machine, "This Mac", or its host's name: step 27); another's, its name. */
export interface Listed {
  name: string;
  label?: string;
  reach: string[];
  home: string;
  state: string;
  since: number | null;
  why: string | null;
  there: string | null;
  /** (step 32.1) a client that dialed in (`galaxia client connect` there), reached back over its own link; absent
   * for a machine this home reaches itself */
  dialed?: boolean;
}

/** What is known of a machine (machines.details): each one listed, and each added by kind and listed no more. */
export interface Details {
  name: string;
  listed: boolean;
  /** added by kind: Remove takes it away, with what adding it made */
  made: boolean;
  kind: string | null;
  python: string | null;
  hostname: string | null;
  home_dir: string | null;
  made_home: boolean | null;
  added: number | null;
  container: { name: string; host: string; image: string } | null;
  copied: { from: string; to: string; how: string; files: number; bytes: number } | null;
  /** (Step 25's "Trouble") what its reach wrote during its last failed try, the lines worth showing (none: up, or an
   * older platform) */
  said?: string | null;
  /** its last failed try's cause in plain words, where one is known */
  hint?: string | null;
  /** when its link is tried next (seconds since the epoch); null while a try is on, or it is up */
  next?: number | null;
  /** the links tried since the machines service started */
  tries?: number | null;
}

export interface Step {
  text: string;
  state: "doing" | "done" | "failed";
  said: string;
}

/** What a job asks: `folder` is there already on `machine`, where `source` (a folder of this Mac) was to be copied. */
export interface Asking {
  id: string;
  kind: string;
  folder: string;
  machine: string;
  source: string;
}

/** An add or a remove -- or (step 27) a Galaxia home started or stopped on a machine -- as it goes. */
export interface Job {
  id: string;
  what: "add" | "remove" | "serve" | "unserve";
  machine: string;
  title: string;
  state: "running" | "done" | "failed";
  error: string;
  steps: Step[];
  started: number;
  ended: number | null;
  result: Record<string, unknown>;
  asking: Asking | null;
}

/** A machine as the page shows it: listed (or added by kind and listed no more), with what is known of it. */
export interface Machine extends Listed {
  local: boolean;
  listed: boolean;
  made: boolean;
  kind: string | null;
  python: string | null;
  hostname: string | null;
  container: Details["container"];
  copied: Details["copied"];
  /** (step 25.3) the agents whose own executor runs there, each as named (none known: []) */
  agents: string[];
  /** (Step 25's "Trouble") its link's, as machines.details says (Details') -- null where it says none */
  said: string | null;
  hint: string | null;
  next: number | null;
  tries: number | null;
}

/** (step 27) A Galaxia home started on a machine (machines.servers): whether it answers now, where it is there. */
export interface Server {
  machine: string;
  state: "running" | "stopped" | "unreachable";
  code: string | null;
  home: string | null;
  port: number | null;
  address: string | null;
  started: number | null;
  commit: string | null;
  /** (step 27.3) the name this machine is listed by in that home while it is lent to it; absent or null: not lent */
  lent?: string | null;
}
