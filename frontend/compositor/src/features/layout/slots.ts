// SLOTS (protocol 1.4; the interface's README, "Slots and dragging"): the screen's own places, each a first party app's
// alone, one app a slot -- its manifest's `[panel] slot`, as the host lists it (any other app's: "panel") -- where the
// page draws that app's panel instead of in a task:
//
//   side       a column at the screen's left, beside the list (the Sidebar's, once the list is an app)
//   overlay    over the whole screen below the top bar, while it is open: opened from the command palette ("Open
//              <app>") or as the app is opened anywhere; closed by Esc, its ×, or its own ui.close
//   corner     the bottom right corner, as tall as it asks (ui.compact_height; 0: hidden)
//   new_tab    a new tab's page, in place of the page's own (new-tab.ts asks `newTabSlot`)
//
// Each one instance, in the first group, opened as the page starts (or the apps found change), its panel's frame made
// once and kept in its place: never moved, as no panel's frame is.
import { firstLine } from "@galaxia/ui/format";
import "./slots.css";
import { frameHooks } from "./app-hooks";
import { L, snap, state } from "./link";
import { refreshNewTab } from "./new-tab";
import type { AppFrame, AppManifest } from "./types";

export const SLOTS = ["side", "overlay", "corner", "new_tab"] as const;
export type Slot = (typeof SLOTS)[number];
/** The most a corner's app may be (ui.compact_height), and its width. */
export const CORNER = { most: 480, width: 360 } as const;

interface Placed {
  app: AppManifest;
  pane: AppFrame;
  box: HTMLElement;
}
const placed = new Map<Slot, Placed>();
let placing: Promise<void> | null = null;

const slotOf = (a: AppManifest): string => (a as AppManifest & { slot?: string }).slot || "panel";

/** The slot's box, made once: where its app's panel goes. */
function boxOf(slot: Slot): HTMLElement {
  const id = `slot-${slot.replace("_", "-")}`;
  let box = document.getElementById(id);
  if (box) return box;
  box = document.createElement("div");
  box.id = id;
  box.className = `slot ${id}`;
  box.dataset.slot = slot;
  if (slot !== "new_tab") document.body.append(box);
  if (slot === "overlay" || slot === "corner") box.hidden = true;
  return box;
}

/** Each slot's app placed, as the apps found now say: one there opened, one gone taken away. */
export function placeSlots(): Promise<void> {
  if (snap()) return Promise.resolve();
  const run = async () => {
    const found = L.appHost.found();
    for (const slot of SLOTS) {
      const app = found.find((a) => slotOf(a) === slot);
      const now = placed.get(slot);
      if (now && (!app || now.app.name !== app.name)) {
        now.pane.destroy();
        now.box.replaceChildren();
        if (slot === "overlay" || slot === "corner") now.box.hidden = true;
        placed.delete(slot);
        document.documentElement.toggleAttribute(`data-slot-${slot}`, false);
      }
      if (app && !placed.has(slot)) await place(slot, app);
    }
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
  if (!group) return;
  let instance;
  try {
    instance = await L.appHost.open(app.name, group, null);
  } catch (e) {
    console.warn(`${app.label}: its ${slot} slot not opened: ${firstLine(String((e as Error).message || e), 200)}`);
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
  box.replaceChildren(pane.node);
  placed.set(slot, { app, pane, box });
  document.documentElement.toggleAttribute(`data-slot-${slot}`, true);
  if (slot === "new_tab") refreshNewTab(true);
}

/** The corner's app's height, as it asks (0: hidden) -> the height it is given. */
function cornerHeight(px: number): number {
  const p = placed.get("corner");
  const h = Math.round(Math.min(CORNER.most, Math.max(0, Number(px) || 0)));
  if (p) {
    p.box.style.setProperty("--slot-h", `${h}px`);
    p.box.hidden = h === 0;
  }
  return h;
}

// ---------------------------------------------------------------- the overlay

let escape: ((ev: KeyboardEvent) => void) | null = null;

/** The overlay's app, if one is placed: what the palette offers to open. */
export function overlayApp(): AppManifest | null {
  return placed.get("overlay")?.app || null;
}
/** Whether the overlay is shown. */
export const overlayOpen = (): boolean => !!placed.get("overlay") && !placed.get("overlay")!.box.hidden;

/** The overlay shown over the screen (its app's panel focused): Esc closes it. */
export function openOverlay(): boolean {
  const p = placed.get("overlay");
  if (!p) return false;
  p.box.hidden = false;
  document.documentElement.setAttribute("data-overlay", "");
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
  const p = placed.get("overlay");
  if (!p) return;
  p.box.hidden = true;
  document.documentElement.removeAttribute("data-overlay");
}

/** The new tab's page, if an app has that slot: its panel's node, to put in the tab's box. */
export function newTabSlot(): HTMLElement | null {
  return placed.get("new_tab")?.pane.node || null;
}
