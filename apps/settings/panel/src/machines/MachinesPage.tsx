// SETTINGS' MACHINES (DESIGN.md, step 25, 1): the machines Galaxia runs agents' commands on -- This Mac first, then each
// one added: its kind, whether it is connected and since when, its Python, the folder copied in -- adding one (a server
// over SSH, a gcloud VM, a container, any command; a folder of this Mac copied in), and removing one Galaxia added
// (with what adding it made; one added otherwise says how to take it off); and (step 27) a Galaxia home of its own
// started on a machine, or stopped. What the machines service does is a job of steps, shown as it goes, and what a job
// asks is answered here; a machine that is down says what failed, with Try again and Diagnose (Trouble.tsx). Its state
// is the store's (store.ts).
import { useEffect, useState, type ReactNode } from "react";
import {
  agentsSaid,
  busy,
  COPIED,
  factsOf,
  FIELDS,
  homeSaid,
  homeMachine,
  hostsOf,
  KINDS,
  kindOf,
  missing,
  nameOf,
  otherFolder,
  reachable,
  removing,
  stateOf,
  troubled,
  type Kind,
} from "./model";
import { add, answer, connect, lend, openForm, remove, serve, showing, unlend, unserve, useMachines } from "./store";
import { Trouble } from "./Trouble";
import { LOCAL, type Job, type Machine, type Server } from "./types";

export function MachinesPage() {
  const s = useMachines();
  useEffect(() => {
    showing(true);
    return () => showing(false);
  }, []);
  const machines = s.machines || [];
  return (
    <div className="mc-page">
      <div className="mc-head">
        <h1>Machines</h1>
        {!s.adding ? (
          <button type="button" className="mc-btn primary" onClick={() => openForm(true)}>
            Add a machine
          </button>
        ) : null}
      </div>
      <p className="mc-lede">Where agents' commands can run. Galaxia reaches each one with your own logins.</p>
      {s.error ? (
        <div className="mc-error" role="alert">
          {s.error}
        </div>
      ) : null}
      {s.opened ? (
        <div className="mc-ask" role="status">
          <span>
            The window onto {s.opened.machine}'s Galaxia is open:{" "}
            <a href={s.opened.url} target="_blank" rel="noreferrer">
              {s.opened.url}
            </a>
          </span>
        </div>
      ) : null}
      {s.adding ? <AddForm machines={machines} /> : null}
      <Jobs jobs={s.jobs} />
      {s.machines === null ? (
        s.error ? null : (
          <p className="mc-quiet">Loading machines…</p>
        )
      ) : (
        <div className="mc-rows" aria-label="Machines">
          {machines.map((m) => (
            <Row key={m.name} m={m} all={machines} busy={busy(s.jobs, m.name)} server={s.servers[m.name] ?? null} />
          ))}
        </div>
      )}
    </div>
  );
}

// ---- a machine

function Row({ m, all, busy: working, server }: { m: Machine; all: Machine[]; busy: boolean; server: Server | null }) {
  const [asking, setAsking] = useState(false);
  const facts = factsOf(m);
  const dot = reachable(m) ? "on" : m.state === "connecting" ? "wait" : "off";
  return (
    <div className="mc-row" data-machine={m.name} data-state={m.local ? "reachable" : m.state}>
      <div className="mc-line">
        <span className={`mc-dot ${dot}`} aria-hidden="true" />
        <span className="mc-name">{nameOf(m)}</span>
        <span className="mc-kind">{kindOf(m, all)}</span>
        <span className="mc-state">{stateOf(m)}</span>
        {m.made && !asking ? (
          <button type="button" className="mc-btn" disabled={working} onClick={() => setAsking(true)}>
            Remove
          </button>
        ) : null}
      </div>
      {facts.length ? <div className="mc-facts">{facts.join(" · ")}</div> : null}
      {m.listed ? <div className="mc-facts mc-agents">{agentsSaid(m)}</div> : null}
      {troubled(m) ? <Trouble m={m} /> : null}
      {m.dialed ? (
        <div className="mc-facts">
          It leaves with <code>galaxia client stop</code> on that machine
        </div>
      ) : !m.local && !m.made ? (
        <div className="mc-facts">
          To remove it: <code>galaxia machines remove {m.name}</code>
        </div>
      ) : null}
      {!m.local && m.listed && !m.dialed ? (
        <HomeThere m={m} server={server} busy={working} here={homeMachine(all)} />
      ) : null}
      {asking ? (
        <div className="mc-ask" role="group" aria-label={`Remove ${m.name}`}>
          <span>{removing(m, all)}</span>
          <button
            type="button"
            className="mc-btn danger"
            onClick={() => {
              setAsking(false);
              void remove(m.name);
            }}
          >
            Remove
          </button>
          <button type="button" className="mc-btn" onClick={() => setAsking(false)}>
            Keep it
          </button>
        </div>
      ) : null}
    </div>
  );
}

// ---- a Galaxia home there (step 27)

/** The machine's own Galaxia home: started by Galaxia (its state; Connect, which opens a window onto it; Stop), or a
 * way to start one -- said first what it does, as it takes minutes and installs Galaxia there. */
function HomeThere({
  m,
  server,
  busy: working,
  here,
}: {
  m: Machine;
  server: Server | null;
  busy: boolean;
  here: string;
}) {
  const [asking, setAsking] = useState<"start" | "stop" | null>(null);
  const can = reachable(m) && !working;
  if (server) {
    return (
      <div className="mc-home" data-home={server.state}>
        <div className="mc-line">
          <span className="mc-facts">{homeSaid(server)}</span>
          {asking === null ? (
            <span className="mc-btns">
              {server.state === "running" ? (
                <button type="button" className="mc-btn primary" disabled={!can} onClick={() => void connect(m.name)}>
                  Connect
                </button>
              ) : null}
              {server.state !== "running" ? (
                <button type="button" className="mc-btn" disabled={!can} onClick={() => void serve(m.name)}>
                  Start it again
                </button>
              ) : null}
              <button type="button" className="mc-btn" disabled={!can} onClick={() => setAsking("stop")}>
                Stop
              </button>
            </span>
          ) : null}
        </div>
        {server.state === "running" || server.lent ? (
          <Lending m={m} server={server} can={can || !!server.lent} here={here} />
        ) : null}
        {asking === "stop" ? (
          <div className="mc-ask" role="group" aria-label={`Stop Galaxia on ${m.name}`}>
            <span>Stops everything of that home, its agents too. Its folders stay on {m.name}.</span>
            <button
              type="button"
              className="mc-btn danger"
              onClick={() => {
                setAsking(null);
                void unserve(m.name);
              }}
            >
              Stop
            </button>
            <button type="button" className="mc-btn" onClick={() => setAsking(null)}>
              Keep it
            </button>
          </div>
        ) : null}
      </div>
    );
  }
  return (
    <div className="mc-home">
      {asking === null ? (
        <button type="button" className="mc-btn" disabled={!can} onClick={() => setAsking("start")}>
          Start Galaxia there
        </button>
      ) : (
        <div className="mc-ask" role="group" aria-label={`Start Galaxia on ${m.name}`}>
          <span>
            Copies this Galaxia to <code>~/galaxia</code> on {m.name}, installs it and starts a home of its own there (
            <code>~/.galaxia</code>). It takes a few minutes. Its first run installs the apps from GitHub, so {m.name}{" "}
            needs access to them.
          </span>
          <button
            type="button"
            className="mc-btn primary"
            onClick={() => {
              setAsking(null);
              void serve(m.name);
            }}
          >
            Start
          </button>
          <button type="button" className="mc-btn" onClick={() => setAsking(null)}>
            Cancel
          </button>
        </div>
      )}
    </div>
  );
}

/** (step 27.3) Whether the home there may run its apps on this machine: a switch, off until the user turns it on --
 * said plainly first what it grants, and asked; turned off, taken back at once. */
function Lending({ m, server, can, here }: { m: Machine; server: Server; can: boolean; here: string }) {
  const [asking, setAsking] = useState(false);
  const lent = !!server.lent;
  return (
    <div className="mc-lend">
      <label className="mc-switch">
        <input
          type="checkbox"
          role="switch"
          checked={lent || asking}
          disabled={!can}
          onChange={() => (lent ? void unlend(m.name) : setAsking(!asking))}
        />
        <span>
          Let its agents and apps run programs on {here}
          {lent ? (
            <em>
              {" "}
              · on, listed there as <code>{server.lent}</code>
            </em>
          ) : null}
        </span>
      </label>
      {asking && !lent ? (
        <div className="mc-ask" role="group" aria-label={`Lend ${here} to Galaxia on ${m.name}`}>
          <span>
            Anything of the Galaxia home on {m.name}, its agents included, can then run programs on {here} as you.
            That's what running its apps here takes (a Browser, a Terminal). Turn it off at any time: what it runs here
            stops at once.
          </span>
          <button
            type="button"
            className="mc-btn danger"
            onClick={() => {
              setAsking(false);
              void lend(m.name);
            }}
          >
            Allow
          </button>
          <button type="button" className="mc-btn" onClick={() => setAsking(false)}>
            Cancel
          </button>
        </div>
      ) : null}
    </div>
  );
}

// ---- adding one

function AddForm({ machines }: { machines: Machine[] }) {
  const [kind, setKind] = useState<Kind>("ssh");
  const [v, setV] = useState<Record<string, string>>({});
  const [sending, setSending] = useState(false);
  const set = (k: string, value: string) => setV((x) => ({ ...x, [k]: value }));
  const needs = missing(kind, v);
  const field = (
    key: string,
    label: string,
    o: { placeholder?: string; optional?: boolean; hint?: ReactNode } = {},
  ) => (
    <label key={key}>
      <span>
        {label}
        {o.optional ? <em> (optional)</em> : null}
      </span>
      <input
        name={key}
        value={v[key] || ""}
        placeholder={o.placeholder}
        spellCheck={false}
        autoComplete="off"
        onChange={(e) => set(key, e.currentTarget.value)}
      />
      {o.hint ? <small>{o.hint}</small> : null}
    </label>
  );
  return (
    <form
      className="mc-form"
      aria-label="Add a machine"
      onSubmit={(e) => {
        e.preventDefault();
        if (needs.length || sending) return;
        setSending(true);
        void add(kind, v).finally(() => setSending(false));
      }}
    >
      <div className="mc-kinds" role="radiogroup" aria-label="Kind">
        {KINDS.map((k) => (
          <label key={k.kind} className={kind === k.kind ? "on" : ""}>
            <input type="radio" name="kind" checked={kind === k.kind} onChange={() => setKind(k.kind)} />
            <b>{k.label}</b>
            <small>{k.about}</small>
          </label>
        ))}
      </div>
      <div className="mc-fields">
        {field("name", "Name", { placeholder: "what Galaxia calls it" })}
        {FIELDS[kind].map((f) => field(f.key, f.label, f))}
        {kind === "container" ? (
          <label>
            <span>Runs on</span>
            <select name="on" value={v.on || LOCAL} onChange={(e) => set("on", e.currentTarget.value)}>
              {hostsOf(machines).map((m) => (
                <option key={m.name} value={m.name}>
                  {nameOf(m)}
                </option>
              ))}
            </select>
          </label>
        ) : null}
        {field("folder", `Copy a folder from ${homeMachine(machines)}`, {
          optional: true,
          placeholder: "~/code/project",
          hint: COPIED,
        })}
      </div>
      <details className="mc-more">
        <summary>More</summary>
        <div className="mc-fields">
          {field("to", "Copy it to", { optional: true, placeholder: "a full path there (your home folder there)" })}
          {field("home", "Galaxia's folder there", { optional: true, placeholder: "~/.galaxia-node" })}
        </div>
      </details>
      <p className="mc-quiet">
        Galaxia checks that Python 3.9 or newer runs there first. It uses your own SSH keys and gcloud or Docker logins,
        and keeps no passwords.
      </p>
      <div className="mc-btns">
        <button type="submit" className="mc-btn primary" disabled={!!needs.length || sending}>
          Add
        </button>
        <button type="button" className="mc-btn" onClick={() => openForm(false)}>
          Cancel
        </button>
        {needs.length ? <span className="mc-need">Needs: {needs.join(", ")}</span> : null}
      </div>
    </form>
  );
}

// ---- what the machines service is doing

function Jobs({ jobs }: { jobs: Job[] }) {
  if (!jobs.length) return null;
  return (
    <section className="mc-jobs" aria-label="Progress">
      {[...jobs].reverse().map((j) => (
        <div key={j.id} className={`mc-job ${j.state}`} data-job={j.what} data-machine={j.machine}>
          <div className="mc-line">
            <b>{j.title}</b>
            <span className="mc-state">
              {j.state === "running" ? "working…" : j.state === "done" ? "done" : "failed"}
            </span>
          </div>
          <ol>
            {j.steps.map((s, i) => (
              <li key={i} className={s.state}>
                <span className="mc-mark" aria-hidden="true">
                  {s.state === "done" ? "✓" : s.state === "failed" ? "✗" : "…"}
                </span>
                {s.text}
                {s.said ? <span className="mc-said"> · {s.said}</span> : null}
              </li>
            ))}
          </ol>
          {j.asking && j.state === "running" ? <Asked key={j.asking.id} job={j} /> : null}
          {j.error ? <p className="mc-err">{j.error}</p> : null}
        </div>
      ))}
    </section>
  );
}

/** What a job asks, answered: a folder there already where a folder of this Mac is to be copied -- into it, another
 * folder there (its full path), or no copy. */
function Asked({ job }: { job: Job }) {
  const a = job.asking!;
  const [other, setOther] = useState<string | null>(null);
  const folder = other === null ? null : otherFolder(other);
  return (
    <div className="mc-ask" role="group" aria-label="Where to copy it">
      <span>
        <code>{a.folder}</code> is already on {a.machine}. Copy <code>{a.source}</code> into it?
      </span>
      {other === null ? (
        <span className="mc-btns">
          <button type="button" className="mc-btn primary" onClick={() => void answer(job.id, "into")}>
            Copy into it
          </button>
          <button type="button" className="mc-btn" onClick={() => setOther("")}>
            Another folder
          </button>
          <button type="button" className="mc-btn" onClick={() => void answer(job.id, "skip")}>
            Don't copy
          </button>
        </span>
      ) : (
        <form
          className="mc-btns"
          onSubmit={(e) => {
            e.preventDefault();
            if (folder) void answer(job.id, "other", folder);
          }}
        >
          <input
            aria-label="Folder there"
            value={other}
            autoFocus
            placeholder={`${a.folder}-2`}
            spellCheck={false}
            onChange={(e) => setOther(e.currentTarget.value)}
          />
          <button type="submit" className="mc-btn primary" disabled={!folder}>
            Copy there
          </button>
          <button type="button" className="mc-btn" onClick={() => setOther(null)}>
            Back
          </button>
        </form>
      )}
    </div>
  );
}
