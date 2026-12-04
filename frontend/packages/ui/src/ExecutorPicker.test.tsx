// The executor picker (DESIGN.md, step 25.3; 25.4), as the Sidebar's start box and Chat's Details draw it: the machines
// This Mac first, the folder offered on each and kept as typed, Move handing back the machine and folder, what the one
// that drew it says of the move said under it.
import { fireEvent, render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ExecutorPicker } from "./ExecutorPicker";
import type { ExecutorChoices } from "./home/executors";

const choices: ExecutorChoices = {
  title: "Where Parser runs its commands · now This Mac · ~/csv",
  machines: [
    { name: "local", label: "This Mac", trouble: "", folder: "/Users/me/csv", now: true },
    { name: "vm", label: "vm", trouble: "unreachable since 5m ago", folder: "~/csv", now: false },
  ],
  machine: "local",
  folder: "/Users/me/csv",
};

describe("the executor picker", () => {
  it("offers each machine and a folder there; Move hands back the one picked; what it is told is said", () => {
    const go = vi.fn();
    const { container, rerender } = render(<ExecutorPicker w={choices} told={{ busy: false, error: "" }} go={go} />);
    expect(container.querySelector(".head")!.textContent).toBe(choices.title);
    const radios = [...container.querySelectorAll<HTMLButtonElement>("[role=radio]")];
    expect(radios.map((r) => r.textContent)).toEqual(["This Macnow", "vmunreachable since 5m ago"]);
    const input = container.querySelector<HTMLInputElement>("input")!;
    fireEvent.click(radios[1]);
    expect(input.value).toBe("~/csv");
    fireEvent.change(input, { target: { value: "~/work/csv " } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(go).toHaveBeenCalledWith({ move: { machine: "vm", folder: "~/work/csv" } });
    rerender(<ExecutorPicker w={choices} told={{ busy: true, error: "" }} go={go} />);
    expect(container.querySelector<HTMLButtonElement>("button.move")!.textContent).toBe("Moving…");
    const refused = { busy: false, error: "Executor: machine vm is unreachable" };
    rerender(<ExecutorPicker w={choices} told={refused} go={go} />);
    expect(container.querySelector(".err")!.textContent).toBe("Executor: machine vm is unreachable");
    fireEvent.change(input, { target: { value: "" } }); // (changed: what it was told no longer said)
    expect(container.querySelector(".err")!.textContent).toBe("");
    fireEvent.click(container.querySelector("button.move")!);
    expect(container.querySelector(".err")!.textContent).toBe("Which folder on vm?");
    expect(go).toHaveBeenCalledTimes(1);
  });
});
