// THE LIST OF ACTORS (aside#agents), in React: its head, then (DESIGN.md 44.8) its Apps part -- every app open, its line
// folding it -- and under "Agents" one tree from the list's top (step 35) -- its folders, its actors, its folds -- and
// its hidden folders, as its view-model has them (model.ts); each drawn where the model puts it, by its key.
import { StrokeIcon } from "@galaxia/ui/Icon";
import { useList } from "./store";
import { drops, Kids, NewForm } from "./Boxes";
import type { ListHost, StartSection } from "./host";
import { PlusMenu } from "./Menus";
import { PinAppsButton, PinnedApps } from "./PinnedApps";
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
        <SectionHead host={host} section="Apps" folded={model.apps.folded} count={model.apps.count} />
        <PinnedApps host={host} />
        <Kids host={host} kids={model.apps.rows} />
      </div>
      <SectionHead host={host} section="Agents" folded={model.agentsFolded} />
      {model.adding ? <NewForm host={host} at={host.formAt()} /> : null}
      {model.empty && !model.agentsFolded ? <div className="servers">{model.empty}</div> : null}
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

function SectionHead({
  host,
  section,
  folded,
  count,
}: {
  host: ListHost;
  section: StartSection;
  folded: boolean;
  count?: number;
}) {
  return (
    <div className="list-section-head" id={section === "Agents" ? "agents-part" : undefined}>
      <div className="part-heading" role="heading" aria-level={3}>
        <button
          className="list-part"
          type="button"
          aria-expanded={!folded}
          title={`${folded ? "Show" : "Fold"} the ${section.toLowerCase()}`}
          onClick={section === "Apps" ? host.toggleApps : host.toggleAgents}
        >
          <span className="caret" aria-hidden="true">
            ▶
          </span>
          <span className="part-name">{section}</span>
          {count === undefined ? null : <span className="part-n">{count}</span>}
        </button>
      </div>
      {section === "Agents" && !host.snapshot ? (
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
      {section === "Apps" ? <PinAppsButton host={host} /> : null}
      <PlusMenu host={host} menu={() => host.aloneMenu(section)} opening={host.aloneOpening} cls="section-add" />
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
