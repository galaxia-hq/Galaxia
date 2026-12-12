// SETTINGS' GALAXIAS (DESIGN.md, step 34; the user's, 2026-12-07): "Start a new server…" and "Look again" at its top,
// each machine's Galaxia folders (OnMachine.tsx), then the servers found in them, each a card with its clients below it
// -- this one first, the page's own, marked -- read only; what couldn't be looked at said below. On a server: Start it
// (stopped), Add a client here (this machine its client, in a folder named), Open (on this machine); on This Galaxia:
// Add a client (on a machine reached), Remove the client -- each asked first (GalaxiaActions.tsx). galaxias.ts's rules.
import { useEffect, useState } from "react";
import { AddClientHere, AddClientOfThis, NewServer, OpenIt, RemoveClient, StartIt } from "./GalaxiaActions";
import { ClientLifecycle, FullClientForm } from "./ClientLifecycle";
import { cards, unread, type InstanceRow, type ServerCard } from "./galaxias";
import { Jobs } from "./Jobs";
import { nameOf } from "./model";
import { MoveServer } from "./MoveServer";
import { FoldersPart } from "./OnMachine";
import { look, showing, useMachines } from "./store";
import { LOCAL, type Machine } from "./types";

/** The jobs a start runs: Galaxias' own (a start, step 27's serve). */
const STARTS = new Set(["start", "serve", "client-connect", "client-upgrade", "client-disconnect", "client-unlist"]);

export function GalaxiasPage() {
  const s = useMachines();
  const [starting, setStarting] = useState(false);
  useEffect(() => {
    showing(true);
    void look();
    return () => showing(false);
  }, []);
  const all = s.machines || [];
  const missed = unread(s.found, all);
  return (
    <div className="mc-page">
      <div className="mc-head">
        <h1>Galaxias</h1>
        {!starting ? (
          <button type="button" className="mc-btn primary" onClick={() => setStarting(true)}>
            Start a new server…
          </button>
        ) : null}
        <button type="button" className="mc-btn mc-again" disabled={s.looking} onClick={() => void look()}>
          {s.looking ? "Searching…" : "Search again"}
        </button>
      </div>
      <p className="mc-lede">
        The marked card shows this Galaxia and where its data server runs. The following cards show Galaxias discovered
        in each machine’s Galaxia folders.
      </p>
      {s.error ? (
        <div className="mc-error" role="alert">
          {s.error}
        </div>
      ) : null}
      {starting ? <NewServer all={all} close={() => setStarting(false)} /> : null}
      <Jobs jobs={s.jobs.filter((j) => STARTS.has(j.what))} />
      {s.machines === null ? (
        s.error ? null : (
          <p className="mc-quiet">Loading Galaxias…</p>
        )
      ) : (
        <>
          <FoldersPart all={all} />
          <div className="mc-servers" aria-label="Servers">
            {cards(all, s.found, s.here).map((c) => (
              <Card key={c.key} c={c} all={all} />
            ))}
          </div>
        </>
      )}
      {s.found === null && s.looking ? <p className="mc-quiet">Searching each machine's Galaxia folders…</p> : null}
      {missed.length ? (
        <div className="mc-unread" role="note" aria-label="Not searched">
          <p>Not everything could be searched:</p>
          <ul>
            {missed.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </div>
      ) : null}
      {s.found ? (
        <details className="mc-details mc-looked">
          <summary>What each folder held</summary>
          {s.found.map((f) => (
            <div key={f.machine} className="mc-facts">
              {f.machine === LOCAL ? nameOf(all.find((m) => m.local) ?? { name: LOCAL }) : f.machine}:{" "}
              {f.error ?? f.folders.join(", ")}
              {f.said.map((x) => (
                <div key={x.folder} className="mc-said">
                  {x.folder}: {x.why}
                </div>
              ))}
            </div>
          ))}
        </details>
      ) : null}
    </div>
  );
}

function Card({ c, all }: { c: ServerCard; all: Machine[] }) {
  return (
    <section className={`mc-server${c.mine ? " mc-this" : ""}`} aria-label={c.head.name}>
      <Row r={c.head} tag={c.mine ? "this page" : null} all={all} />
      {c.mine ? <MoveServer all={all} /> : null}
      <div className="mc-clients" aria-label="Its clients">
        {c.clients.map((r) => (
          <Row key={r.key} r={r} tag={null} all={all} server={c.head} />
        ))}
        {c.note ? <p className="mc-quiet mc-none">{c.note}</p> : null}
      </div>
    </section>
  );
}

/** What can be done to an instance, by what it is (module doc). */
function Actions({ r, all, server }: { r: InstanceRow; all: Machine[]; server?: InstanceRow }) {
  if (r.what === "this")
    return (
      <>
        <AddClientOfThis all={all} />
        <FullClientForm server={r} all={all} />
      </>
    );
  if (r.what === "client-of-this")
    return (
      <>
        {server ? <FullClientForm server={server} all={all} replace={r.machine} /> : null}
        <RemoveClient r={r} />
      </>
    );
  if (r.what === "server" && !r.running) return <StartIt r={r} all={all} />;
  // (a client joins a server on another machine, step 32: this machine's own are opened, not joined)
  if (r.what === "server")
    return (
      <>
        {r.here ? <OpenIt r={r} /> : <AddClientHere r={r} all={all} />}
        <FullClientForm server={r} all={all} />
      </>
    );
  return (
    <>
      {r.what === "client" && r.here && r.running && !r.noWindow ? (
        r.server === "stopped" ? (
          <span className="mc-facts">Its server isn't running</span>
        ) : (
          <OpenIt r={r} />
        )
      ) : null}
      <ClientLifecycle r={r} all={all} />
    </>
  );
}

function Row({ r, tag, all, server }: { r: InstanceRow; tag: string | null; all: Machine[]; server?: InstanceRow }) {
  return (
    <div className="mc-row" data-instance={r.key} data-state={r.running ? "running" : "stopped"}>
      <div className="mc-line">
        <span className={`mc-dot ${r.running ? "on" : "off"}`} aria-hidden="true" />
        <span className="mc-name">{r.name}</span>
        {r.kind ? <span className="mc-kind">{r.kind}</span> : null}
        {tag ? (
          <span className="mc-tag" title="The Galaxia whose page you're looking at">
            {tag}
          </span>
        ) : null}
        <span className="mc-actions">
          <Actions r={r} all={all} server={server} />
        </span>
      </div>
      {r.where ? <div className="mc-facts mc-where">{r.where}</div> : null}
      {r.lines.map((line) => (
        <div key={line} className="mc-facts mc-agents">
          {line}
        </div>
      ))}
    </div>
  );
}
