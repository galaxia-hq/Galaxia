// Each `galaxia` object's Session, kept apart from the object (which shows only the definition's calls): what the
// system tier binds its calls with (system.ts).
import { Invalid } from "./errors.ts";
import type { Session } from "./session.ts";

const SESSIONS = new WeakMap<object, Session>();

export function remember(galaxia: object, session: Session): void {
  SESSIONS.set(galaxia, session);
}

export function sessionOf(galaxia: object): Session {
  const s = SESSIONS.get(galaxia);
  if (!s) throw new Invalid("not a galaxia object of @galaxia/app's");
  return s;
}
