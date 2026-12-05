// The list's head and its own buttons, and the bar for the actors selected, in React: what they draw, and what a press,
// or an item of their menus, calls of the page.
import { fireEvent, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { HeadParts } from "./Head";
import type { ListHost } from "./host";
import { FullButton, ListButtons } from "./ListButtons";
import { PickBar, type PickBarHost } from "./PickBar";

const span = (cls: string) => Object.assign(document.createElement("span"), { className: cls });
afterEach(() => document.body.replaceChildren());

describe("the list's head", () => {
  /** Its "+" of what starts outside every group: its menu (group-moves.ts's aloneMenu), nothing starting there
   * (`why`) or an actor on its own and the coordinator agent over everything. */
  const alone = (why = "") => ({
    key: "self:new",
    busy: false,
    off: false,
    title: why || "New outside every group",
    label: "New outside every group",
    head: "New outside every group",
    items: why
      ? []
      : [
          { text: "Agent", run: () => {} },
          { text: "Coordinator agent", run: () => {} },
        ],
  });
  const host = (more: Partial<ListHost> = {}) =>
    ({
      snapshot: false,
      outsideCan: () => false,
      outsideDrop: vi.fn(),
      newGroup: vi.fn(),
      aloneMenu: () => alone(),
      aloneOpening: vi.fn(),
      icon: () => span("icon"),
      listButtons: () => ({ mode: "list", hidden: false, pane: false }),
      setListMode: vi.fn(),
      setListHidden: vi.fn(),
      iconPath: () => "M2 2h12",
      crew: () => null,
      ...more,
    }) as unknown as ListHost;

  it('draws its title, the drop outside every group, a new group, its "+" and its own buttons', () => {
    const h = host();
    const { container } = render(<HeadParts host={h} merged={true} />);
    expect([...container.children].map((n) => n.tagName.toLowerCase() + "." + n.className)).toEqual([
      "h2.",
      "div.outside-drop",
      "button.gf-new",
      "button.act start new-actor new-more alone-new", // a group's "+" (Menus.tsx's PlusMenu), its own class besides
      "span.list-btns",
    ]);
    fireEvent.click(container.querySelector(".gf-new")!);
    expect(h.newGroup).toHaveBeenCalled();
    const plus = container.querySelector<HTMLButtonElement>(".alone-new")!;
    expect(plus.getAttribute("data-pop")).toBe("self:new");
    expect(plus.getAttribute("aria-haspopup")).toBe("menu"); // its menu, as a group's "+"
    expect(plus.getAttribute("aria-label")).toBe("New outside every group");
    expect(plus.querySelector(".icon")).not.toBeNull(); // the "+" icon, not "+" written and an actor's mark
    expect(plus.textContent).toBe("");
    fireEvent.click(container.querySelector(".lb-fold")!);
    expect(h.setListMode).toHaveBeenCalledWith("folded");
    fireEvent.click(container.querySelector(".lb-hide")!);
    expect(h.setListHidden).toHaveBeenCalledWith(true);
  });
  it("in a group of its own's home and in a snapshot, neither the drop nor the new buttons", () => {
    const { container } = render(<HeadParts host={host({ snapshot: true, aloneMenu: () => null })} merged={false} />);
    expect([...container.children].map((n) => n.tagName.toLowerCase())).toEqual(["h2", "span"]);
  });
  it('its "+" with nothing to start says why, pressed or not', () => {
    const h = host({ aloneMenu: () => alone("Make a group first") });
    const { container } = render(<HeadParts host={h} merged={true} />);
    const plus = container.querySelector<HTMLButtonElement>(".alone-new")!;
    expect(plus.disabled).toBe(true);
    expect(plus.title).toBe("Make a group first");
  });
  it("its buttons say the list's shape: folded, hidden; in a pane's page, no hiding; the top bar's, full or not", () => {
    const h = host();
    const { container, rerender } = render(
      <ListButtons info={{ mode: "folded", hidden: true, pane: false }} host={h} />,
    );
    expect(container.querySelector(".lb-fold")!.getAttribute("aria-label")).toBe("Open the list");
    expect(container.querySelector(".lb-hide")!.getAttribute("aria-pressed")).toBe("true");
    rerender(<ListButtons info={{ mode: "list", hidden: false, pane: true }} host={h} />);
    expect([...container.children].map((b) => b.className)).toEqual(["list-btn lb-fold"]);
    const set = vi.fn();
    rerender(<FullButton full={true} set={set} />);
    fireEvent.click(container.querySelector(".lb-full")!);
    expect(set).toHaveBeenCalledWith(false);
  });
});

describe("the bar for the actors selected", () => {
  const host = (run = vi.fn()): PickBarHost & { run: typeof run } => ({
    run,
    icon: (name) => span(`icon ${name}`),
    saveIcon: () => span("bookmark"),
    closeIcon: () => span("x"),
    moveMenu: () => ({
      head: "Move 2 actors to",
      items: [
        { mark: span("top-mark"), text: "Top of g", run },
        { icon: "folder", text: "Work", depth: 1, run },
      ],
    }),
    save: vi.fn(),
    close: vi.fn(),
    clear: vi.fn(),
  });
  it("says how many, and saves, closes and clears them", () => {
    const h = host();
    const { container } = render(<PickBar m={{ n: 2, allSaved: true, group: "g" }} host={h} />);
    expect(container.querySelector(".n")!.textContent).toBe("2 selected");
    const [, save, close, clear] = [...container.querySelectorAll("button")];
    expect(save.textContent).toBe("Unsave");
    fireEvent.click(save);
    expect(h.save).toHaveBeenCalledWith(false);
    fireEvent.click(close);
    expect(h.close).toHaveBeenCalled();
    expect(clear.getAttribute("aria-label")).toBe("Clear the selection");
    fireEvent.click(clear);
    expect(h.clear).toHaveBeenCalled();
  });
});
