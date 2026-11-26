// LINKS TO A PLACE IN SETTINGS (`ag://settings/<where>`, its manifest's [[links]]): what the page opens Settings at --
// its logo's menu ("Open Settings": `general`; "Manage apps" and a new tab's "Apps…": `apps`), a home with no model set
// (`model`: the model's box focused, the keyboard asked of the page),
// an agent's request to install an app come in (`request/<id>`) -- and any link to it an agent writes.
import { askRequest, reload, select, useCatalog } from "./apps/store";
import { galaxia } from "./galaxia";
import { useSettings } from "./general/store";
import { show } from "./Settings";

/** Link `form` (its values) opened: its part shown, and there what it names. */
export async function opened(form: string, values: Record<string, unknown>): Promise<void> {
  switch (form) {
    case "general":
      return show("general");
    case "model":
      show("general");
      await useSettings
        .getState()
        .load()
        .catch(() => {});
      await new Promise((r) => requestAnimationFrame(r)); // (once drawn)
      await galaxia()
        .ui.requestFocus()
        .catch(() => {});
      document.getElementById("cfg-model-name")?.focus();
      return;
    case "apps":
      return show("apps");
    case "apps/<name>":
      show("apps");
      return select(String(values.name || ""), true);
    case "request/<id>": {
      show("apps");
      await reload();
      const r = (useCatalog.getState().got?.requests || []).find((x) => x.id === String(values.id || ""));
      if (r && useCatalog.getState().dialog?.kind !== "agent") askRequest(r);
      return;
    }
  }
}
