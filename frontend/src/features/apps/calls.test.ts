// The page answers every call a panel makes (calls.ts): each call of the definition whose `where` is "both" or "panel"
// (galaxia-calls.gen.ts) is answered once, opened as a stream, or answered by the kit itself -- and nothing else is.
import { describe, expect, it } from "vitest";
import { ANSWERS, KIT_ANSWERS, STREAMS } from "./calls";
import { CALLS } from "./galaxia-calls.gen";

describe("the page's answers to a panel's calls", () => {
  it("answer each of the definition's, as it is answered", () => {
    for (const [name, c] of Object.entries(CALLS)) {
      const how = [name in ANSWERS, name in STREAMS, KIT_ANSWERS.has(name)].filter(Boolean);
      expect(how, name).toHaveLength(1);
      expect(name in STREAMS || (KIT_ANSWERS.has(name) && c.stream), `${name}: a stream`).toBe(c.stream);
    }
  });

  it("answer none it hasn't", () => {
    for (const name of [...Object.keys(ANSWERS), ...Object.keys(STREAMS), ...KIT_ANSWERS])
      expect(CALLS[name], name).toBeDefined();
  });
});
