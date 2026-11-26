// SETTINGS, the panel: its two parts, one shown at a time -- General (the page's look; ag's settings: the Gatherer's
// model, a new group's defaults, the harnesses ag runs, config.toml itself) and Apps (the app manager) -- picked in its
// bar, or by a link to a place in it (links.ts: `ag://settings/<where>`), and the app manager's dialogs over both.
import { useEffect } from "react";
import { AppsPage } from "./apps/AppsPage";
import { Dialogs } from "./apps/Dialogs";
import { closeDialog, reload, select, useCatalog } from "./apps/store";
import { AgSettings } from "./general/AgSettings";
import { Look } from "./general/Look";
import { useSettings } from "./general/store";
import { create } from "zustand";

export type Part = "general" | "apps";

/** The part shown. */
export const useShown = create<{ part: Part }>()(() => ({ part: "general" }));

/** Part `part` shown, read again: the app manager's apps (and whether any has an update), ag's settings. */
export function show(part: Part): void {
  useShown.setState({ part });
  if (part === "apps") void reload(true);
  else
    void useSettings
      .getState()
      .load()
      .catch(() => {});
}

function Bar() {
  const part = useShown((s) => s.part);
  const tab = (id: Part, label: string) => (
    <button
      type="button"
      id={`nav-${id}`}
      role="tab"
      aria-selected={part === id}
      aria-controls={`part-${id}`}
      className={part === id ? "on" : ""}
      onClick={() => show(id)}
    >
      {label}
    </button>
  );
  return (
    <div className="st-bar">
      <h1>Settings</h1>
      <div className="st-tabs" role="tablist" aria-label="Settings">
        {tab("general", "General")}
        {tab("apps", "Apps")}
      </div>
    </div>
  );
}

function General() {
  return (
    <div className="st-general" id="part-general" role="tabpanel" aria-labelledby="nav-general">
      <section className="st-sec">
        <h2 className="st-h">This page</h2>
        <Look />
      </section>
      <section className="st-sec">
        <h2 className="st-h">ag</h2>
        <section className="cfg" id="cfg">
          <AgSettings />
        </section>
      </section>
    </div>
  );
}

export function Settings() {
  const part = useShown((s) => s.part);
  useEffect(() => {
    // Esc: the dialog open closed (Radix's own, first), else an app's details; else the page's (the kit passes it on)
    const key = (ev: KeyboardEvent) => {
      if (ev.key !== "Escape" || ev.defaultPrevented) return;
      if (closeDialog()) return ev.preventDefault();
      if (useShown.getState().part === "apps" && useCatalog.getState().sel) {
        select(null);
        ev.preventDefault();
      }
    };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, []);
  return (
    <div className="st-panel">
      <Bar />
      <div className="st-body">
        {part === "general" ? (
          <General />
        ) : (
          <div className="st-apps" id="part-apps" role="tabpanel" aria-labelledby="nav-apps">
            <AppsPage />
          </div>
        )}
      </div>
      <Dialogs />
    </div>
  );
}
