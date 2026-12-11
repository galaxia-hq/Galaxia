// Sidebar shortcuts are kept by app name, so closing an instance leaves its pin in place.
import type { MouseEvent } from "react";
import { appMarkImg } from "../frame/apps";
import { appPanels, appSelected } from "../frame/shown";
import { launchPinnedApp, openableApps } from "../frame/starts";
import * as prefs from "../page/prefs";
import type { MenuInfo } from "./host";
import { L, S } from "./link";
import { CTX, renderAgents } from "./list";
import { selectApp } from "./task-acts";
import { hasPanel } from "./tasks";
import type { AppManifest } from "./types";

const PINS_KEY = "ag-platform-app-pins";
const readPins = () => new Set((prefs.list(PINS_KEY) ?? []).filter((name): name is string => typeof name === "string"));
let pins = readPins();
const opening = new Set<string>();
const pinChoices = () => openableApps().filter(hasPanel);
const instances = () => CTX.home.gatherers.flatMap((g) => CTX.apps(g.name));

export function followAppPins(): void {
  window.addEventListener("storage", (ev) => {
    if (ev.key !== PINS_KEY && ev.key !== null) return;
    pins = readPins();
    if (S().home) renderAgents();
  });
}

export function pinMenu(): MenuInfo | null {
  const choices = pinChoices();
  if (!choices.length) return null;
  return {
    head: "Pin apps",
    items: choices.map((app) => {
      const pinned = pins.has(app.name);
      return {
        text: `${pinned ? "Unpin" : "Pin"} ${app.label}`,
        mark: app.mark ? appMarkImg(app) : null,
        icon: "app",
        run: () => {
          if (pinned) pins.delete(app.name);
          else pins.add(app.name);
          prefs.keep(PINS_KEY, [...pins]);
          renderAgents();
        },
      };
    }),
  };
}

export function pinnedApps(): { app: AppManifest; open: boolean }[] {
  if (!pins.size) return [];
  const choices = new Map(pinChoices().map((app) => [app.name, app]));
  const open = new Set(instances().map((i) => i.app.name));
  return [...pins].flatMap((name) => {
    const app = choices.get(name);
    return app ? [{ app, open: open.has(name) }] : [];
  });
}

export async function openPinnedApp(app: AppManifest, ev: MouseEvent<HTMLButtonElement>): Promise<void> {
  const name = app.name;
  if (opening.has(name)) return;
  opening.add(name);
  try {
    const candidates = instances().filter((o) => o.app.name === name);
    const focused = appSelected();
    const visible = appPanels();
    const existing =
      candidates.find((o) => o.id === focused) ?? candidates.find((o) => visible.has(o.id)) ?? candidates[0];
    if (existing) {
      await selectApp(existing.group, existing, ev);
    } else {
      await launchPinnedApp(app, ev.currentTarget);
    }
  } catch (err) {
    L.panes.paneNote(`${app.label}: ${(err as Error).message}`);
  } finally {
    opening.delete(name);
  }
}
