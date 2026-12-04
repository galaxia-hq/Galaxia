// machines 1.0's client and types: GENERATED from galaxia/core/machines/machines.json by
// `python -m galaxia.utils.rpc.generate` -- not edited by hand (`--check`, and its test, fail when it is
// stale). Plain TypeScript over client.ts's RpcClient (Node and Bun, no dependencies).

import { type CallOptions, type ClientOptions, RpcClient, type RpcFeed } from "../../../../utils/rpc/client.ts";

export const INTERFACE = "machines";
export const VERSION = "1.0";

/** a machine, as machines.json lists it */
export interface Machine {
	/** its name: letters, digits, '.', '_', '-' (not 'local') */
	name: string;
	/** the command that runs a Python 3 on it, its program to follow: ["ssh", "vm", "python3"], ["ssh", "vm", "docker",
	 * "exec", "-i", "sbx-7", "python3"] (a trailing "-" dropped)
	 */
	reach: string[];
	/** its Galaxia folder there (~ its user's home): the bundle, its supervisor's run/ and logs/ */
	home: string;
}

/** how a machine is reached now */
export type Reach = "connecting" | "reachable" | "unreachable";

/** a machine as its link is now */
export interface State {
	name: string;
	state: Reach;
	/** since when (time.time()) */
	since: number;
	/** why it is unreachable: how its last link ended, or its last try failed */
	why: string | null;
	/** links tried since the service started */
	tries: number;
	/** its supervisor's pid there (its last link's) */
	pid: number | null;
	/** whether its last link started its supervisor */
	started: boolean | null;
	/** the bundle its far end runs */
	version: string | null;
	/** whether its last link sent the bundle (it had not that version) */
	sent: boolean | null;
	/** its Python's version */
	python: number[] | null;
	/** its Galaxia folder's real path there */
	there: string | null;
	/** its host name, as it says */
	machine: string | null;
}

/** add's arguments. */
export interface AddArgs {
	name: string;
	reach: string[];
	home?: string;
}

/** remove's arguments. */
export interface RemoveArgs {
	name: string;
}

/** list's arguments. */
export interface ListArgs {
}

/** state's arguments. */
export interface StateArgs {
	name?: string | null;
}

/** watch's arguments. */
export interface WatchArgs {
}

/** machines's ops, typed, over client.ts's RpcClient: `MachinesClient.connect(path)`, connected on its first call. A
 * call resolves with its answer, or rejects with an RpcError of the kind it is answered with.
 */
export class MachinesClient {
	readonly rpc: RpcClient;

	constructor(rpc: RpcClient) {
		this.rpc = rpc;
	}

	static connect(path: string, options: ClientOptions = {}): MachinesClient {
		return new MachinesClient(new RpcClient(path, { ...options, interface: INTERFACE, version: VERSION }));
	}

	/** A machine listed and a link kept up to it from now on. Refused: a name not one, or taken, or a reach not a command.
	 */
	add(args: AddArgs, options: CallOptions = {}): Promise<Machine> {
		return this.rpc.call("add", args, options) as Promise<Machine>;
	}

	/** A machine no longer listed: its link closed, its socket on the home removed. What runs in its supervisor there runs
	 * on. Whether there was one.
	 */
	remove(args: RemoveArgs, options: CallOptions = {}): Promise<boolean> {
		return this.rpc.call("remove", args, options) as Promise<boolean>;
	}

	/** The machines listed, as machines.json says. */
	list(args: ListArgs = {}, options: CallOptions = {}): Promise<Machine[]> {
		return this.rpc.call("list", args, options) as Promise<Machine[]>;
	}

	/** Each machine's link as it is now (`name`: that one's alone; not_found where it is not listed). */
	state(args: StateArgs = {}, options: CallOptions = {}): Promise<State[]> {
		return this.rpc.call("state", args, options) as Promise<State[]>;
	}

	/** Each machine's State, then each again as it changes (a machine removed: its last State, `unreachable`, its `why`
	 * saying so), until the watcher hangs up.
	 */
	watch(args: WatchArgs = {}, options: CallOptions = {}): Promise<RpcFeed<State>> {
		return this.rpc.feed("watch", args, options) as Promise<RpcFeed<State>>;
	}
}

/** Its own errors' kinds (beside rpc's: client.ts's RpcError.kind). */
export const ERRORS = [] as const;
