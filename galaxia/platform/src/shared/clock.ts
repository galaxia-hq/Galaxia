// The one "now" of the platform (DESIGN.md, step 15, section 2's shared modules): the computer's clock, or -- a test's
// fixed clock, --clock-behind SECONDS -- held that far behind it, as the Python server's `_hold_clock` patched
// time.time; its apps' processes are told the same (GALAXIA_CLOCK_BEHIND: galaxia_app's held clock).
export const CLOCK_ENV = "GALAXIA_CLOCK_BEHIND";

export class Clock {
  /** seconds it is held behind the computer's */
  readonly behind: number;

  constructor(behind = 0) {
    this.behind = behind;
  }

  /** Seconds since the epoch, as Python's time.time() is: a float. */
  now(): number {
    return Date.now() / 1000 - this.behind;
  }
}
