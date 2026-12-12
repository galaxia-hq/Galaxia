import { closeHow } from "@galaxia/ui/home/status";
import { galaxia } from "../../core/features/galaxia";
import { parse as parseKey } from "../../core/model/keys";
import { drawAppClosing, instanceClosed } from "./app-panels";
import { appActor } from "./app-hooks";
import type { PageHome } from "../../core/page/types";
import { snap } from "./common";
import { paneNote } from "./heads";
import * as H from "./home";
import { closeItem } from "./items";
import { shownPanels } from "./open";
import { taskFacts } from "./remember";
import { loadHome } from "./page-data";
import type { Actor, Pane } from "./types";

const how = (actor: Actor) => closeHow(H.CTX, actor as Parameters<typeof closeHow>[1]);

export function canCloseAgent(group: string | null, channel: string | null): boolean {
  const actor = group && channel && appActor(group, channel);
  return !!actor && !!how(actor);
}

/** The controls in the compositor's own header, used before Chat's frame is available. */
export function bindPaneActions(pane: Pane): void {
  const minimize = document.createElement("button");
  minimize.type = "button";
  minimize.className = "pane-minimize";
  minimize.title = "Minimize pane · remove from the tab";
  minimize.setAttribute("aria-label", "Minimize pane");
  minimize.innerHTML =
    '<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M4 8h8" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>';
  minimize.addEventListener("click", () => {
    if (pane.g && pane.c) void closeItem(pane.g, pane.c);
  });
  pane.close.title = "Close session";
  pane.close.setAttribute("aria-label", pane.close.title);
  pane.close.addEventListener("click", () => {
    if (pane.g && pane.c) void closeAgent(pane.g, pane.c);
  });
  const actions = document.createElement("div");
  actions.className = "pane-actions";
  pane.close.before(actions);
  actions.append(minimize, pane.close);
  drawPaneActions(pane);
}

export function drawPaneActions(pane: Pane): void {
  pane.close.hidden = !canCloseAgent(pane.g, pane.c);
  const actions = pane.close.parentElement;
  if (actions?.classList.contains("pane-actions")) actions.hidden = snap() || !pane.g || !pane.c;
}

async function endAgent(actor: Actor): Promise<void> {
  const action = how(actor);
  if (action) await galaxia.system.agents[action](actor.session!.session_id);
}

export async function closeAgent(group: string, channel: string): Promise<void> {
  const actor = appActor(group, channel);
  if (!actor || !how(actor)) return;
  try {
    await endAgent(actor);
    await closeItem(group, actor.channel);
    await loadHome();
  } catch (err) {
    paneNote(`Could not close the session: ${(err as Error).message}`);
  }
}

const closingApps = new Map<string, Promise<void>>();
export const appClosing = (id: string): boolean => closingApps.has(id);

export function endApp(group: string, instance: string): Promise<void> {
  const pending = closingApps.get(instance);
  if (pending) return pending;
  const request = Promise.resolve()
    .then(() => galaxia.system.apps.close(group, instance))
    .catch(async (error: unknown) => {
      // Another window may have closed it, or the server may have closed it before losing the reply.
      const home = (await galaxia.system.home.read({ topics: ["instances"] }).catch(() => null)) as Pick<
        PageHome,
        "instances"
      > | null;
      if (!home?.instances || Object.hasOwn(home.instances, instance)) throw error;
    })
    .then(() => instanceClosed(group, instance))
    .finally(() => {
      closingApps.delete(instance);
      drawAppClosing(instance);
    });
  closingApps.set(instance, request);
  drawAppClosing(instance);
  return request;
}

export async function closeApp(group: string, instance: string): Promise<void> {
  try {
    await endApp(group, instance);
  } catch (err) {
    paneNote(`Could not close the app: ${(err as Error).message}`);
  }
}

/** End this tab's apps and sessions. Take the list before a close can change the task or tab. */
export async function closeTabItems(tasks: string[], shown: boolean): Promise<boolean> {
  if (snap()) return false;
  const panels = shown ? shownPanels() : [];
  const actors = new Set<Actor>();
  const apps = new Map<string, string>();
  for (const key of tasks) {
    const { group } = parseKey(key);
    const saved = shown ? null : taskFacts(key);
    const items = shown
      ? panels.filter((panel) => panel.key === key).map((panel) => panel.item)
      : saved
        ? [
            ...(saved.first && !saved.shut ? [saved.first] : []),
            ...saved.rest,
            ...saved.apps.map((app) => H.appItem(app.id)),
          ]
        : [];
    for (const item of items) {
      if (H.isAppItem(item)) apps.set(item.slice(H.APP_ITEM.length), group);
      else {
        const actor = appActor(group, item);
        if (actor) actors.add(actor);
      }
    }
  }

  const stopped = await Promise.allSettled([...actors].map(endAgent));
  const closed = await Promise.allSettled([...apps].map(([id, group]) => endApp(group, id)));
  if (actors.size) void loadHome().catch(() => {});
  const errors = [...stopped, ...closed].filter((result) => result.status === "rejected");
  if (errors.length)
    paneNote(`Could not close everything in the tab: ${errors.map((error) => error.reason.message).join(", ")}`);
  return errors.length === 0;
}
