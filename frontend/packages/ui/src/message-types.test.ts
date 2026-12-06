// message-types.ts: the marker of an agent message's type read off its very start, as the agent layer's
// message_types.py reads it (the same messages, the same answers: tests/test_message_types.py).
import { describe, expect, it } from "vitest";
import { unmarked } from "./message-types";

describe("an agent message's type, read off its start", () => {
  it("takes a known marker off, the blank lines after it too", () => {
    expect(unmarked("[type=persistent_message]\n\nDone: it works.")).toEqual(["persistent_message", "Done: it works."]);
    expect(unmarked("  [type = progress_update] Checking the logs")).toEqual(["progress_update", "Checking the logs"]);
    expect(unmarked("[type=progress_update]")).toEqual(["progress_update", ""]);
  });
  it("leaves a malformed marker, or one not at the start, as written", () => {
    expect(unmarked("[type=final] x")).toEqual([null, "[type=final] x"]);
    expect(unmarked("Done [type=progress_update]")).toEqual([null, "Done [type=progress_update]"]);
    expect(unmarked("No marker.")).toEqual([null, "No marker."]);
  });
});
