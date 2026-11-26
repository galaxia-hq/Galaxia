// A SHIM, until step 5a's second part lands (DESIGN.md, "The end", step 5): the page's own answers to the system tier's
// page calls Settings makes -- those whose `where` is "panel" (the compositor's to answer for whoever asks: the page's
// own features through its `galaxia`, core/api/galaxia.ts; a first party panel through its frame, features/apps/
// host.ts): `config.look` (the page's look, as picked), `notify.leave` (whether the page may notify on the computer)
// and `notify.say` (a short note the page shows). The page's server never answers them (where "panel"). Each is filled
// by the feature that has what it answers with (features/page/look.ts, features/notify/), as the page starts.
//
// Step 5a's page answers take its place -- every page call, for the page and every frame, checked as theirs -- and this
// module goes, with its two uses (galaxia.ts's `own`, host.ts's `shimmed`).

type Answer = (args: Record<string, unknown>) => unknown;

/** The calls answered so, by their definition names: what each feature fills. */
export const SHIMMED = ["config.look", "notify.leave", "notify.say"] as const;
export type Shimmed = (typeof SHIMMED)[number];

const answers: Partial<Record<Shimmed, Answer>> = {};

/** `call` answered by `fn` from now on (the feature that has what it answers with). */
export function answerPage(call: Shimmed, fn: Answer): void {
  answers[call] = fn;
}

/** The page's answer to `call`, if this shim answers it: a promise of it (rejected as the page refuses it); else null. */
export function shimmed(call: string, args: Record<string, unknown>): Promise<unknown> | null {
  const fn = (SHIMMED as readonly string[]).includes(call) ? answers[call as Shimmed] : undefined;
  if (!fn) return null;
  return Promise.resolve().then(() => fn(args));
}
