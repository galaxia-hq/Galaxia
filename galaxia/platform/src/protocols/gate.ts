// What the gate offers the other parts (DESIGN.md, step 15, section 2: `Gate.call(caller, call, args)`; each part
// registers its `Answers`, the calls it answers): who makes a call, what an answer is given, and a connection's
// transport (front/ hands each socket to the gate as one).
import type { CheckedManifest } from "@galaxia/protocol";

/** Who makes a call (application_layer/server/apps/capabilities.py's Principal): an app -- its manifest as the
 * installer found it, first party or not -- or the compositor, the page itself, Galaxia's own: trusted as a first
 * party app, bound to no instance of its own (`instanced` false: a call of its bound to an instance only where it names
 * one, any app's), making only the calls it `serves` (null: an app's, all its manifest lets it). */
export interface Principal {
  name: string;
  manifest: CheckedManifest;
  firstParty: boolean;
  instanced: boolean;
  serves: ReadonlySet<string> | null;
}

/** An app's instance, as a call is bound to one: its id, its app, its group, its folder. */
export interface Bound {
  id: string;
  app: string;
  gatherer: string;
  folder?: string | null;
}

/** What an answer is given of the call it answers. */
export interface CallContext {
  who: Principal;
  /** the instance the call is bound to, if any */
  instance: Bound | null;
  /** the connection's seat, as the shared files know an editor */
  seat: string;
  /** the panel's connection's id, of a panel's call */
  panel: string | null;
  /** aborted once the caller cancels it or goes */
  signal: AbortSignal;
}

/** A stream of items, as a call answers one: its items as they come, and what to do when it is cancelled. */
export class Streamed {
  readonly items: AsyncIterable<unknown>;
  readonly cancel?: () => void;

  constructor(items: AsyncIterable<unknown>, cancel?: () => void) {
    this.items = items;
    this.cancel = cancel;
  }
}

/** A call's answer: its value (a promise's), a Streamed, or an error thrown (an AppError's kind and message). */
export type Answer = (c: CallContext, args: Record<string, unknown>) => unknown;

/** A call refused, or failed: its kind ("refused", "not_found", "invalid", "gone", "busy", ...) and its status, as the
 * Python server's AppError carried them. */
export class AppError extends Error {
  readonly status: number;
  readonly kind: string;

  constructor(message: string, status = 400, kind = "") {
    super(message);
    this.name = "AppError";
    this.status = status;
    this.kind = kind;
  }
}

/** What the gate offers: a part's answers registered; a call made, checked and handed to the part that answers it. */
export interface Calls {
  answer(part: string, answers: Record<string, Answer>): void;
}

/** A connection's way to the other side (a WebSocket, front/'s): a message sent, the connection closed. */
export interface Transport {
  send(message: Record<string, unknown>): Promise<void>;
  close(code: number): void;
}

/** A connection, as the gate holds it: what the other side said given to it, and its end. */
export interface Connection {
  /** a message of the other side's, its bytes in place */
  receive(message: Record<string, unknown>): void;
  /** the other side went */
  closed(): void;
}

/** An app's instance found by what a call names: none yet before places/ (step 15.3) is here. */
export interface Instances {
  /** the instance a call of the compositor's names ({id, gatherer}): any app's */
  named(d: unknown): Bound;
  /** the instance an app names: one of its own */
  of(app: string, d: unknown): Bound;
  /** the agents attached to an instance */
  agentsOf(instance: Bound): string[];
}

/** The connections front/ hands the gate (main.ts wires them): the page's own, and a panel's -- an instance's, or an
 * agent pane's (`instance` null) -- `origin` the platform's own as the panel names this host. */
export interface Sockets {
  page(transport: Transport): Connection;
  /** null: no such app to hold a panel of */
  panel(app: string, instance: Bound | null, transport: Transport, origin: string): Connection | null;
}
