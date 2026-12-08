import { describe, expect, it } from "vitest";
import { LOCAL, type MachineSeen } from "./executors";
import { instanceLabel, instanceName, instancesOffered, kindOf, runsOnOffered, THIS_GALAXIA } from "./instances";

const seen = (name: string, more: Partial<MachineSeen> = {}): MachineSeen => ({
  name,
  reach: [],
  home: "",
  state: "reachable",
  since: null,
  why: null,
  there: null,
  ...more,
});
const machines = [
  seen(LOCAL, { label: "This Mac" }),
  seen("mac-client", { client: true }),
  seen("box"),
  seen("vm", { state: "unreachable", since: 1000 }),
  seen("spare", { used: false }),
];

describe("instances (step 34)", () => {
  it("names each by instance, its kind after it: this home This Galaxia, never a machine's name", () => {
    expect(["local", null, "mac-client", "box", "gone"].map((n) => kindOf({ machines }, n))).toEqual([
      "server",
      "server",
      "full client",
      "backend-only client",
      "backend-only client",
    ]);
    expect([instanceName(LOCAL), instanceName(undefined), instanceName("box")]).toEqual([
      THIS_GALAXIA,
      THIS_GALAXIA,
      "box",
    ]);
    expect(["local", "mac-client", "box"].map((n) => instanceLabel({ machines }, n))).toEqual([
      "This Galaxia",
      "mac-client · a full client",
      "box · a backend-only client",
    ]);
  });

  it("offers every instance this home uses (in its order), for commands; only it and its full clients for where an agent runs", () => {
    const ago = (t: number | null | undefined) => `${t} s`;
    expect(instancesOffered({ machines }, ago)).toEqual([
      { name: LOCAL, label: "This Galaxia", trouble: "", kind: "server" },
      { name: "mac-client", label: "mac-client · a full client", trouble: "", kind: "full client" },
      { name: "box", label: "box · a backend-only client", trouble: "", kind: "backend-only client" },
      {
        name: "vm",
        label: "vm · a backend-only client",
        trouble: "unreachable since 1000 s",
        kind: "backend-only client",
      },
    ]);
    expect(runsOnOffered({ machines }).map((i) => i.name)).toEqual([LOCAL, "mac-client"]);
    // (a home listing none: itself alone)
    expect(runsOnOffered({ machines: [] }).map((i) => i.label)).toEqual([THIS_GALAXIA]);
  });
});
