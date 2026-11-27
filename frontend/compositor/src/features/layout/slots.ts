// SLOTS (protocol 1.4; the interface's README, "Slots and dragging"): the screen's own places, each a first party app's
// alone, one app a slot -- its manifest's `[panel] slot`, as the host lists it (any other app's: "panel") -- where the
// page draws that app's panel instead of in a task:
//
//   side       a column at the screen's left, beside the list (the Sidebar's, once the list is an app)
//   overlay    over the whole screen below the top bar, while it is open -- any number of apps, one shown at a time
//              (Monitor, Groups): opened from the command palette ("Open <app>"), or by the page (`openOverlay`);
//              closed by Esc, or its own ui.close
//   corner     the bottom right corner, as tall as it asks (ui.compact_height; 0: out of sight, still laid out, so its
//              panel can measure what it would draw), drawing its own: no box of the page's around it (Notifications'
//              pop-ups, each a card of its own, over everything but a dialog)
//   new_tab    a new tab's page, in place of the page's own (new-tab.ts asks `newTabSlot`)
//
// Each app one instance, in the first group, opened as the page starts (or the apps found change), its panel's frame
// made once and kept in its place: never moved, as no panel's frame is (but the new tab's: put in the tab's box, which
// the Apps page also draws in).
import { firstLine } from "@galaxia/ui/format";
import "./slots.css";
import { galaxia } from "../../core/features";
import { frameHooks } from "./app-hooks";
import { L, snap, state } from "./link";
import { refreshNewTab } from "./new-tab";
import type { AppFrame, AppManifest } from "./types";

export const SLOTS = ["side", "overlay", "corner", "new_tab"] as const;
export type Slot = (typeof SLOTS)[number];
/** The most a corner's app may be (ui.compact_height). */
export const CORNER = { most: 480 } as const;

interface Placed {
  slot: Slot;
  app: AppManifest;
  pane: AppFrame;
  box: HTMLElement;
}
/** What is placed, by app: one app in each slot, but the overlay's (any number, one shown at a time). */
const placed = new Map<string, Placed>();
let placing: Promise<void> | null = null;

const slotOf = (a: AppManifest): string => (a as AppManifest & { slot?: string }).slot || "panel";
const inSlot = (slot: Slot): Placed[] => [...placed.values()].filter((p) => p.slot === slot);

/** The slot's box, made once: where its apps' panels go. */
function boxOf(slot: Slot): HTMLElement {
  const id = `slot-${slot.replace("_", "-")}`;
  let box = document.getElementById(id);
  if (box) return box;
  box = document.createElement("div");
  box.id = id;
  box.className = `slot ${id}`;
  box.dataset.slot = slot;
  if (slot !== "new_tab") document.body.append(box);
  if (slot === "overlay") box.hidden = true;
  if (slot === "corner") box.toggleAttribute("data-empty", true);
  return box;
}

/** Each slot's app placed, as the apps found now say: one there opened, one gone taken away. */
export function placeSlots(): Promise<void> {
  if (snap()) return Promise.resolve();
  const run = async () => {
    const found = L.appHost.slotted().filter((a) => (SLOTS as readonly string[]).includes(slotOf(a)));
    for (const [name, p] of [...placed]) {
      const now = found.find((a) => a.name === name);
      if (now && slotOf(now) === p.slot) continue;
      p.pane.destroy();
      p.pane.node.remove();
      placed.delete(name);
      if (p.slot !== "overlay" || !inSlot("overlay").length) {
        if (p.slot === "overlay") p.box.hidden = true;
        if (p.slot === "corner") p.box.toggleAttribute("data-empty", true);
        document.documentElement.toggleAttribute(`data-slot-${p.slot}`, false);
      }
    }
    const wanted = found.filter((app) => {
      const slot = slotOf(app) as Slot;
      return !placed.has(app.name) && (slot === "overlay" || !inSlot(slot).length); // (one app a slot)
    });
    // the side's column made at once, its frame to come: the page moves once, now, not as its instance opens
    for (const app of wanted)
      if (slotOf(app) === "side") document.documentElement.toggleAttribute("data-slot-side", true);
    for (const app of wanted) await place(slotOf(app) as Slot, app);
  };
  placing = (placing || Promise.resolve()).then(run, run);
  return placing;
}

/** The first group, once the home is read (the apps may be read first). */
async function firstGroup(): Promise<string | null> {
  for (let i = 0; i < 300 && !state.home; i++) await new Promise((r) => setTimeout(r, 100));
  return state.home?.gatherers[0]?.name || null;
}

async function place(slot: Slot, app: AppManifest): Promise<void> {
  const group = await firstGroup();
  if (!group) return void document.documentElement.toggleAttribute(`data-slot-${slot}`, inSlot(slot).length > 0);
  let instance;
  try {
    // (through the page's galaxia, the system tier's apps.open: the compositor's own, not the reader's route, so that
    // what the page opens for its own places is not among the opens a test or an app follows)
    instance = (await galaxia.system.apps.open(app.name, group)) as unknown as Parameters<typeof L.newPanel>[1];
  } catch (e) {
    console.warn(`${app.label}: its ${slot} slot not opened: ${firstLine(String((e as Error).message || e), 200)}`);
    document.documentElement.toggleAttribute(`data-slot-${slot}`, inSlot(slot).length > 0);
    return;
  }
  const box = boxOf(slot);
  const pane = L.newPanel(app, instance, {
    ...frameHooks(),
    close: () => (slot === "overlay" ? closeOverlay() : undefined), // (the others are always there)
    slotHeight: (px) => cornerHeight(px),
  });
  pane.node.classList.add("slot-pane");
  pane.node.dataset.slot = slot;
  if (slot === "overlay") {
    pane.node.hidden = true; // (shown as it is opened)
    box.append(pane.node);
  } else box.replaceChildren(pane.node);
  placed.set(app.name, { slot, app, pane, box });
  document.documentElement.toggleAttribute(`data-slot-${slot}`, true);
  if (slot === "new_tab") refreshNewTab(true);
}

/** The corner's app's height, as it asks (0: none, out of sight) -> the height it is given. */
function cornerHeight(px: number): number {
  const p = inSlot("corner")[0];
  const h = Math.round(Math.min(CORNER.most, Math.max(0, Number(px) || 0)));
  if (p) {
    p.box.style.setProperty("--slot-h", `${h}px`);
    p.box.toggleAttribute("data-empty", h === 0);
  }
  return h;
}

// ---------------------------------------------------------------- the overlay

let escape: ((ev: KeyboardEvent) => void) | null = null;
let shown: Placed | null = null;

/** The overlay's apps placed: what the palette offers to open. */
export function overlayApps(): AppManifest[] {
  return inSlot("overlay").map((p) => p.app);
}
/** Whether the overlay is shown (one of its apps). */
export const overlayOpen = (): boolean => !!shown && !shown.box.hidden;

/** Overlay app `name` shown over the screen (none named: the first), its panel focused: Esc closes it. -> whether it
 * is one placed. */
export function openOverlay(name?: string): boolean {
  const p = (name ? placed.get(name) : inSlot("overlay")[0]) || null;
  if (!p || p.slot !== "overlay") return false;
  for (const q of inSlot("overlay")) q.pane.node.hidden = q !== p;
  shown = p;
  p.box.hidden = false;
  document.documentElement.setAttribute("data-overlay", p.app.name);
  p.pane.frame.focus();
  if (!escape) {
    escape = (ev) => {
      if (ev.key !== "Escape" || ev.defaultPrevented || !overlayOpen()) return;
      ev.preventDefault();
      ev.stopPropagation();
      closeOverlay();
    };
    document.addEventListener("keydown", escape, true);
  }
  return true;
}
export function closeOverlay(): void {
  if (!shown) return;
  shown.box.hidden = true;
  shown = null;
  document.documentElement.removeAttribute("data-overlay");
}

/** The new tab's page, if an app has that slot: its panel's node, to put in the tab's box. */
export function newTabSlot(): HTMLElement | null {
  return inSlot("new_tab")[0]?.pane.node || null;
}
