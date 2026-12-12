import type { ComponentPropsWithRef, ReactNode } from "react";

// a chip of the line: what it is, its value, its drop-down or box a click away (none: it is off) -- the trigger of its
// drop-down or box, which hands it its handlers, its ref and its state (Radix's Slot: `rest`)
export function Chip({
  pop,
  label,
  on,
  children,
  ...rest
}: {
  pop: string;
  label: string;
  title: string;
  on: boolean;
  children: ReactNode;
} & ComponentPropsWithRef<"button">) {
  return (
    <button type="button" className="nt-chip" data-pop={pop} disabled={!on} {...rest}>
      <span className="lbl">{label}</span>
      {children}
      {on ? (
        <span className="caret down" aria-hidden="true">
          ▾
        </span>
      ) : null}
    </button>
  );
}
