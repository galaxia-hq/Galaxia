// The TypeScript platform is built part by part (DESIGN.md, step 15, section 7: one phase a part); what a part not
// here yet would answer is told so -- in these words, so the conformance suite tells it from a difference.

/** Each part not built in the frame (15.2), and the phase that ports it. */
export const PHASES: Readonly<Record<string, string>> = {
  relationships: "15.3",
  reader: "15.3",
  overview: "15.4",
  apps: "15.5",
  agents: "15.6",
  live_docs: "15.7",
  tool_gateway: "15.8",
  installer: "15.9",
};

/** The words every "not here yet" answer has. */
export const NOT_HERE_YET = "not here yet";

/** `what`: not here yet, the part (and its phase) that brings it named. */
export function notHereYet(what: string, part: string | null): string {
  return part && PHASES[part]
    ? `${what}: ${NOT_HERE_YET} (the TypeScript platform's ${part}/, step ${PHASES[part]})`
    : `${what}: ${NOT_HERE_YET} (the TypeScript platform)`;
}
