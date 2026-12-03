// What connections/services/ offers the other parts (DESIGN.md, step 15, section 2: `Agents`, `Log`, the calls back's
// registry): the agent service's calls as a part makes them, the log service's, and the calls back a part answers.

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

/** The log service's calls (log.json's ops). */
export interface LogCalls {
  call(op: string, args?: Record<string, unknown>): Promise<unknown>;
  feed(op: string, args?: Record<string, unknown>): Promise<Feed>;
}
