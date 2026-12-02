import { afterEach, describe, expect, it } from "vitest";
import { framesHeld, hold, madeNode, type Held } from "./FrameHost";

// (drawn by the test files' own root: src/vitest.setup.tsx, as the App draws the host in the page)

const held: Held[] = [];
/** A frame in a box of its own, made in `place` as a panel's is -> its box, its frame, and what lets it go. */
function panel(place: Element, name: string) {
  const got: { box?: HTMLElement; frame?: HTMLIFrameElement } = {};
  const h = hold(
    place,
    <section ref={(e) => void (e && (got.box = e))} className="panel" data-name={name}>
      <iframe ref={(f) => void (f && (got.frame = f))} title={name} />
    </section>,
  );
  held.push(h);
  return { box: madeNode(got.box, name), frame: madeNode(got.frame, `${name}'s frame`), held: h };
}
/** What happens to `place`'s children from now on -> what tells, once asked, each child taken out or put in since. */
function watch(place: Element): () => string[] {
  const o = new MutationObserver(() => {});
  o.observe(place, { childList: true });
  const name = (n: Node) => (n as HTMLElement).dataset?.name ?? n.nodeName;
  return () => {
    const records = o.takeRecords();
    o.disconnect();
    return records.flatMap((r) => [
      ...[...r.removedNodes].map((n) => `out ${name(n)}`),
      ...[...r.addedNodes].map((n) => `in ${name(n)}`),
    ]);
  };
}
const names = (place: Element) => [...place.children].map((c) => (c as HTMLElement).dataset.name ?? c.nodeName);

afterEach(() => {
  for (const h of held.splice(0)) h.release();
  document.body.replaceChildren();
});

describe("the frame host", () => {
  it("makes an element in its place at once, after what is there, its nodes given to its refs as hold returns", () => {
    const place = document.createElement("div");
    const theirs = document.createElement("p");
    place.append(theirs);
    document.body.append(place);
    const a = panel(place, "a");
    expect(a.box.parentElement).toBe(place);
    expect(a.frame.parentElement).toBe(a.box);
    expect(place.firstChild).toBe(theirs); // (a portal: what was there stays, first)
    expect(names(place)).toEqual(["P", "a"]);
    expect(framesHeld()).toBe(1);
  });

  it("keeps each place's elements in the order made: one made later goes after, one let go comes out, none is moved", () => {
    const place = document.createElement("div");
    document.body.append(place);
    const a = panel(place, "a"),
      b = panel(place, "b");
    const seen = watch(place);
    const c = panel(place, "c");
    b.held.release();
    const d = panel(place, "d");
    expect(names(place)).toEqual(["a", "c", "d"]);
    expect(seen()).toEqual(["in c", "out b", "in d"]); // (a and c never taken out and put back: never moved)
    expect([a.box.isConnected, b.box.isConnected, c.box.isConnected, d.box.isConnected]).toEqual([
      true,
      false,
      true,
      true,
    ]);
    expect(framesHeld()).toBe(3);
  });

  it("never draws an element again: what its owner sets on it stays, and it stays the same element", () => {
    const place = document.createElement("div");
    document.body.append(place);
    const a = panel(place, "a");
    a.box.classList.add("placed");
    a.box.hidden = true;
    a.box.style.order = "2";
    panel(place, "b");
    panel(document.body, "elsewhere");
    expect(place.firstElementChild).toBe(a.box);
    expect(a.box.firstElementChild).toBe(a.frame);
    expect(a.box.className).toBe("panel placed");
    expect(a.box.hidden).toBe(true);
    expect(a.box.style.order).toBe("2");
  });

  it("keeps the places apart: one place's elements let go leave the others' as they are", () => {
    const one = document.createElement("div"),
      two = document.createElement("div");
    document.body.append(one, two);
    const a = panel(one, "a"),
      b = panel(two, "b");
    const seen = watch(two);
    a.held.release();
    expect(one.children.length).toBe(0);
    expect(two.firstElementChild).toBe(b.box);
    expect(seen()).toEqual([]);
    a.held.release(); // (twice: nothing more)
    expect(framesHeld()).toBe(1);
  });

  it("puts what goes at the page's own level in the body where the page has no root's box of its own", () => {
    const got: { label?: HTMLElement } = {};
    held.push(hold(null, <div ref={(e) => void (e && (got.label = e))} className="drag-label" />));
    expect(madeNode(got.label, "the label").parentElement).toBe(document.body);
  });
});
