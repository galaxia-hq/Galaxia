// THE LIST OF ACTORS (aside#agents), in React: its head, then (DESIGN.md 44.8) its Apps part -- every app open, its line
// folding it -- and under "Agents" one tree from the list's top (step 35) -- its folders, its actors, its folds -- and
// its hidden folders, as its view-model has them (model.ts); each drawn where the model puts it, by its key.
import { useList } from "./store";
import { drops, Kids, NewForm, NodeView } from "./Boxes";
import type { ListHost } from "./host";
import { HeadParts } from "./Head";
import type { AppsPart, HiddenRow, ListModel } from "./rows";

export function AgentList() {
  const model = useList((s) => s.model),
    host = useList((s) => s.host);
  if (!model || !host) return null;
  return (
    <>
      <Head host={host} model={model} />
      {model.wait ? (
        <div className="list-wait" role="status">
          {model.wait}
        </div>
      ) : null}
      {model.adding ? <NewForm host={host} at={host.formAt()} /> : null}
      {model.empty ? <div className="servers">{model.empty}</div> : null}
      {model.apps ? <Apps host={host} part={model.apps} /> : null}
      <div className={"list-part agents-part" + (model.apps ? "" : " first")} role="heading" aria-level={3}>
        <span className="part-name">Agents</span>
      </div>
      {model.top.map((n) => (
        <NodeView key={n.key} host={host} n={n} />
      ))}
      {model.hidden.length ? <Hidden host={host} hidden={model.hidden} /> : null}
    </>
  );
}

/** The list's head, held at its top as it scrolls (Head.tsx); what is dragged dropped on it, at the list's top. */
function Head({ host, model }: { host: ListHost; model: ListModel }) {
  return (
    <div className="aside-head" {...drops(host, null, () => {})}>
      <HeadParts host={host} merged={model.merged} />
    </div>
  );
}

/** (DESIGN.md 44.8) The Apps part: its line ("Apps", how many), a button folding it -- folded, only the apps shown --
 * then its apps, and its line of those whose agents are all closed. */
function Apps({ host, part }: { host: ListHost; part: AppsPart }) {
  return (
    <div className="apps-part" id="apps-part" role="group" aria-label="Apps">
      <button
        className="list-part"
        type="button"
        aria-expanded={part.folded ? "false" : "true"}
        title={part.folded ? "Show the apps" : "Fold the apps"}
        onClick={() => host.toggleApps()}
      >
        <span className="caret" aria-hidden="true">
          ▶
        </span>
        <span className="part-name">Apps</span>
        <span className="part-n">{part.count}</span>
      </button>
      <Kids host={host} kids={part.rows} />
      {part.closed ? <NodeView host={host} n={part.closed} /> : null}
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
