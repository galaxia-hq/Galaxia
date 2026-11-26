// A call's failure, by its kind, as galaxia_interface's errors.py has them: each kind a class, so an app tells them
// apart with `instanceof` -- and `Busy` is a `Refused` that may pass later (an agent's terminal busy), as code written
// before it reads it.

/** A failure: its `kind`, a word both sides know ("refused", "busy", "not_found", "gone", "invalid", or another). */
export class GalaxiaError extends Error {
  readonly kind: string;
  constructor(message: string, kind = "error") {
    super(message || kind);
    this.kind = kind;
    this.name = "GalaxiaError";
  }
}

/** Not allowed: a capability the app did not ask for, an agent not its to message. */
export class Refused extends GalaxiaError {
  constructor(message: string, kind = "refused") {
    super(message, kind);
    this.name = "Refused";
  }
}

/** A refusal that may pass later: an agent's terminal busy, a dialog open in it. Retry it; not the others. */
export class Busy extends Refused {
  constructor(message: string) {
    super(message, "busy");
    this.name = "Busy";
  }
}

/** No such thing: an instance, a tool, a call the other side doesn't know. */
export class NotFound extends GalaxiaError {
  constructor(message: string) {
    super(message, "not_found");
    this.name = "NotFound";
  }
}

/** The other side went away, or what was asked of ended. */
export class Gone extends GalaxiaError {
  constructor(message: string) {
    super(message, "gone");
    this.name = "Gone";
  }
}

/** Malformed: an argument missing, or of the wrong type. */
export class Invalid extends GalaxiaError {
  constructor(message: string) {
    super(message, "invalid");
    this.name = "Invalid";
  }
}

const KINDS: Readonly<Record<string, new (message: string) => GalaxiaError>> = {
  refused: Refused,
  busy: Busy,
  not_found: NotFound,
  gone: Gone,
  invalid: Invalid,
};

/** A failure of `kind`, as its class: one of a kind not among these (a newer side's) still carries it. */
export function errorOf(kind: string | null | undefined, message?: string | null): GalaxiaError {
  const k = kind || "error";
  const Kind = KINDS[k];
  return Kind ? new Kind(String(message || k)) : new GalaxiaError(String(message || k), k);
}

/** Any error as a GalaxiaError: one already, or one carrying a `kind` (the protocol's failures), else of kind "error". */
export function asGalaxiaError(e: unknown): GalaxiaError {
  if (e instanceof GalaxiaError) return e;
  const kind = e && typeof e === "object" ? (e as { kind?: unknown }).kind : undefined;
  return errorOf(typeof kind === "string" ? kind : "error", String((e as Error)?.message ?? e));
}

/** A route's failure, by its kind, as the status the panel's request is answered with. */
export const STATUS: Readonly<Record<string, number>> = { invalid: 400, refused: 403, not_found: 404, busy: 409 };
