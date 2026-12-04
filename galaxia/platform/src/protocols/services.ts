// What connections/services/ offers the other parts (DESIGN.md, step 15, section 2: `Agents`, `Log`, the calls back's
// registry): the agent service's calls as a part makes them, the log service's, and the calls back a part answers --
// and (step 23) a machine's supervisor's, as apps/ starts and reaches an app's backend through it.
import type { Duplex } from "node:stream";

/** A feed's items as they come; `cancel()` when no longer wanted. */
export interface Feed<T = unknown> extends AsyncIterable<T> {
  cancel(): void;
}

/** The agent service's calls (agent_api.json's ops), over the connection now: a read asked again on the next connection
 * where the one it was asked on ends first. */
export interface AgentCalls {
  call(op: string, args?: Record<string, unknown>, options?: { timeoutMs?: number }): Promise<unknown>;
  feed(op: string, args?: Record<string, unknown>): Promise<Feed>;
}

/** A call back's answer: its value (a promise's); an error thrown its error. */
export type CallbackAnswer = (args: Record<string, unknown>) => unknown;

/** The calls back a part answers: `service` ("application", "contributions") and its calls, by name. */
export interface Callbacks {
  answer(service: string, calls: Record<string, CallbackAnswer>): void;
}

/** A process as a supervisor's `list` says it (galaxia/core/supervisor/supervisor.py, protocol 2). */
export interface Supervised {
  name: string;
  pid: number;
  owner: string;
  state: string;
  code: number | null;
  labels: Record<string, unknown>;
  restart: string;
  output: string;
  stream: boolean;
}

/** A machine's supervisor, as the platform is its client (connections/services/supervisor.ts): what it starts is its
 * own, and it reaches only that. Each refusal a SupervisorError: "refused" (what the supervisor said) or "gone". */
export interface SupervisorCalls {
  start(spec: Record<string, unknown>): Promise<{ pid: number; name: string }>;
  list(): Promise<Supervised[]>;
  stop(name: string, wait?: number | null): Promise<void>;
  restart(name: string, spec?: Record<string, unknown> | null): Promise<number>;
  label(name: string, labels: Record<string, unknown>): Promise<void>;
  /** its exit code once it has exited, waited for up to `timeout` seconds (null: not in time) */
  wait(name: string, timeout: number): Promise<number | null>;
  collect(name: string): Promise<number | null>;
  /** the process's stdin and stdout, a connection of its own (its output "stream") -> [it, the process's pid] */
  stream(name: string): Promise<[Duplex, number]>;
  /** a raw stream to a port (127.0.0.1) or a Unix socket on its machine, a connection of its own */
  connect(to: { port: number } | { path: string }): Promise<Duplex>;
}

/** The machines service's calls (galaxia/core/machines/machines.json's ops: add, remove, list, state, watch). */
export interface MachinesCalls {
  call(op: string, args?: Record<string, unknown>): Promise<unknown>;
  feed(op: string, args?: Record<string, unknown>): Promise<Feed>;
}

/** The log service's calls (log.json's ops). */
export interface LogCalls {
  call(op: string, args?: Record<string, unknown>): Promise<unknown>;
  feed(op: string, args?: Record<string, unknown>): Promise<Feed>;
}
