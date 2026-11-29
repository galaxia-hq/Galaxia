import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { pressedNow, pressOver, start, whenUnpressed } from "./pressed";

const press = (type: string, init: PointerEventInit = {}) =>
  document.body.dispatchEvent(
    new PointerEvent(type, { bubbles: true, isPrimary: true, pointerId: 1, button: 0, buttons: 1, ...init }),
  );

describe("a press on the list keeps what it is on", () => {
  beforeAll(start);
  afterEach(() => {
    pressOver();
    vi.useRealTimers();
  });

  it("takes what comes at once with no press down", () => {
    const take = vi.fn();
    whenUnpressed("home", take);
    expect(take).toHaveBeenCalledOnce();
  });

  it("takes what came during a press once it is released, after its click: the latest of each kind, in turn", () => {
    vi.useFakeTimers();
    const took: string[] = [];
    press("pointerdown");
    expect(pressedNow()).toBe(true);
    whenUnpressed("home", () => took.push("home 1"));
    whenUnpressed("draw", () => took.push("draw"));
    whenUnpressed("home", () => took.push("home 2"));
    press("pointerup", { buttons: 0 });
    expect(took).toEqual([]); // (its click first)
    vi.runAllTimers();
    expect(took).toEqual(["draw", "home 2"]);
  });

  it("takes it as the press becomes a drag (pressOver), and as a move says it was let go unheard", () => {
    const take = vi.fn();
    press("pointerdown");
    whenUnpressed("home", take);
    pressOver();
    expect(take).toHaveBeenCalledOnce();
    press("pointerdown");
    whenUnpressed("home", take);
    press("pointermove", { buttons: 0 });
    expect(take).toHaveBeenCalledTimes(2);
  });

  it("holds no longer than a few seconds, a release unheard and no move since", () => {
    vi.useFakeTimers();
    const take = vi.fn();
    press("pointerdown");
    whenUnpressed("home", take);
    vi.advanceTimersByTime(2000);
    expect(take).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1500);
    expect(take).toHaveBeenCalledOnce();
  });

  it("holds nothing for a press of another button", () => {
    const take = vi.fn();
    press("pointerdown", { button: 2, buttons: 2 });
    whenUnpressed("home", take);
    expect(take).toHaveBeenCalledOnce();
  });
});
