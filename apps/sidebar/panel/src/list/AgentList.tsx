// The expanded Sidebar shows the app dock above the agent tasks and folder tree.
import { StrokeIcon } from "@galaxia/ui/Icon";
import { useList } from "./store";
import { drops, Kids, NewForm } from "./Boxes";
import type { ListHost } from "./host";
import { PlusMenu } from "./Menus";
import { AppDock, PinAppsButton } from "./PinnedApps";
import { HeadParts } from "./Head";
import type { HiddenRow } from "./rows";

export function AgentList() {
  const model = useList((s) => s.model),
    host = useList((s) => s.host);
  if (!model || !host) return null;
  return (
    <>
      <Head host={host} />
      {model.wait ? (
        <div className="list-wait" role="status">
          {model.wait}
        </div>
      ) : null}
      <div className="apps-part" id="apps-part" role="group" aria-label="Apps">
        <div className="list-section-head">
          <div className="part-heading part-name dock-heading" role="heading" aria-level={3}>
            Apps
          </div>
          <PinAppsButton host={host} />
          <PlusMenu host={host} menu={() => host.aloneMenu("Apps")} opening={host.aloneOpening} cls="section-add" />
        </div>
        <AppDock host={host} />
      </div>
      <SectionHead host={host} folded={model.agentsFolded} />
      {model.adding ? <NewForm host={host} at={host.formAt()} /> : null}
      {model.empty && !model.agentsFolded ? <div className="servers">{model.empty}</div> : null}
      <Kids host={host} kids={model.tasks} />
      <Kids host={host} kids={model.top} />
      {!model.agentsFolded && model.hidden.length ? <Hidden host={host} hidden={model.hidden} /> : null}
    </>
  );
}

/** The list's head, held at its top as it scrolls (Head.tsx); what is dragged dropped on it, at the list's top. */
function Head({ host }: { host: ListHost }) {
  return (
    <div className="aside-head" {...drops(host, null, () => {})}>
      <HeadParts host={host} />
    </div>
  );
}

function SectionHead({ host, folded }: { host: ListHost; folded: boolean }) {
  return (
    <div className="list-section-head" id="agents-part">
      <div className="part-heading" role="heading" aria-level={3}>
        <button
          className="list-part"
          type="button"
          aria-expanded={!folded}
          title={folded ? "Show the agents" : "Fold the agents"}
          onClick={host.toggleAgents}
        >
          <span className="caret" aria-hidden="true">
            ▶
          </span>
          <span className="part-name">Agents</span>
        </button>
      </div>
      {!host.snapshot ? (
        <button
          className="section-add"
          type="button"
          title="New folder"
          aria-label="New folder"
          onClick={host.newFolder}
        >
          <StrokeIcon d={host.iconPath("folderNew")} size={15} />
        </button>
      ) : null}
      <PlusMenu host={host} menu={() => host.aloneMenu("Agents")} opening={host.aloneOpening} cls="section-add" />
    </div>
  );
}

/** The hidden folders, folded under a line: each with a button showing it again. */
function Hidden({ host, hidden }: { host: ListHost; hidden: HiddenRow[] }) {
  return (
    <details className="hidden-list" id="hidden-folders">
      <summary>{`${hidden.length} hidden folder${hidden.length === 1 ? "" : "s"}`}</summary>
      {hidden.map((h) => (
        <div className="hidden-row" key={h.f.id}>
          <span className="gname">{h.title}</span>
          <button type="button" onClick={() => host.setHidden(h.f.id, false)}>
            Show
          </button>
        </div>
      ))}
    </details>
  );
}
