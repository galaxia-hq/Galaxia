import { fireEvent, render } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { actorOf, harnessInfoOf, homeOf, sessionOf } from "../core/api/testing";
import { AgentSection } from "./Own";

it("offers only installed switch targets declared by the current harness", async () => {
  const switchHarness = vi.fn().mockResolvedValue(undefined);
  const home = homeOf({
    harnesses: ["claude", "codex", "pi"],
    harness_info: {
      claude: harnessInfoOf({ label: "Claude Code", switch_targets: ["codex", "unavailable"] }),
      codex: harnessInfoOf({ label: "Codex" }),
      pi: harnessInfoOf({ label: "Pi" }),
      unavailable: harnessInfoOf({ label: "Unavailable" }),
    },
  });
  const info = actorOf("c1", { harness: "claude", session: sessionOf({ harness: "claude" }) });
  const { container: node } = render(
    <AgentSection
      feed={{ key: "g:c1", info, home, agent: null, snapshot: false, views: [], current: "details", now: 0 }}
      host={{ showView: vi.fn(), switchHarness }}
    />,
  );
  const buttons = [...node.querySelectorAll<HTMLButtonElement>(".own-row.harness button")];
  expect(buttons.map((button) => button.textContent)).toEqual(["Switch to Codex"]);
  fireEvent.click(buttons[0]);
  await vi.waitFor(() => expect(node.querySelector("[role=status]")).toBeNull());
  expect(switchHarness).toHaveBeenCalledWith("codex");
});
