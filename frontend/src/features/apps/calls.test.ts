// What the page answers of a panel's calls (calls.ts): every `ui` call of the definition (galaxia-calls.gen.ts) is
// answered one way -- by the page, by the kit itself, or over the panel's own connection -- every call for both sides
// goes over that connection, and the page answers of those only the old kit's (COMPAT), each once.
import { describe, expect, it } from "vitest";
import { ANSWERS, COMPAT, KIT_ANSWERS, ON_SOCKET, STREAMS, isCall } from "./calls";
import { CALLS } from "./galaxia-calls.gen";

describe("the page's answers to a panel's calls", () => {
  it("answer each of the definition's `ui` calls one way, a stream as a stream", () => {
    for (const [name, c] of Object.entries(CALLS)) {
      if (c.where !== "panel") continue;
      const how = [name in ANSWERS, name in STREAMS, KIT_ANSWERS.has(name), ON_SOCKET.has(name)].filter(Boolean);
      expect(how, name).toHaveLength(1);
      if (name in ANSWERS) expect(c.stream, name).toBe(false);
      if (name in STREAMS) expect(c.stream, name).toBe(true);
    }
  });

  it("send every call for both sides over the panel's connection, and answer of those the old kit's alone", () => {
    for (const [name, c] of Object.entries(CALLS)) if (c.where === "both") expect(ON_SOCKET.has(name), name).toBe(true);
    const answered = [...Object.keys(ANSWERS), ...Object.keys(STREAMS)].filter((n) => !n.startsWith("ui."));
    expect(answered.sort()).toEqual([...COMPAT].sort());
    for (const name of [...Object.keys(ANSWERS), ...Object.keys(STREAMS)]) {
      expect(CALLS[name], name).toBeDefined();
      expect(isCall(name), name).toBe(true);
    }
    expect(isCall("docs.listing")).toBe(false); // (over the connection)
    expect(isCall("ui.on_message")).toBe(false);
  });
});
