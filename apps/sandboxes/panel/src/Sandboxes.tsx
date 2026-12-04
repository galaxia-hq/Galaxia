// SANDBOXES' PANEL: the machines Galaxia reaches -- this Mac first, each its kind, whether it is connected and since
// when, the tasks whose commands run there -- adding one (four kinds, a folder of this Mac copied in), removing one the
// app added, and where a task's commands run: a machine and a folder there picked for it (opened on a task by the
// task's menu in the list: the link task/<group>/<task>). What the backend does is a job of steps, shown as it goes.
import { useEffect, useMemo, useRef, useState, type ReactNode, type Ref } from "react";
import {
  COPIED,
  FIELDS,
  KINDS,
  LOCAL,
  addBody,
  defaultFolder,
  kindOf,
  machineShown,
  missing,
  placesOf,
  reachable,
  runningOn,
  runsOn,
  stateOf,
  type Job,
  type Kind,
  type Machine,
  type PanelHome,
  type Place,
  type State,
} from "./model";

/** What the panel asks of what is around it: its backend, the home followed, the overlay closed. */
export interface PanelHost {
  request(path: string, body?: Record<string, unknown>): Promise<unknown>;
  close(): void;
}

const errorOf = (e: unknown): string => String((e as Error)?.message || e);
/** What the picker has picked: a place (its key), a machine, a folder there. */
type Pick_ = { place: string; machine: string; folder: string };

export function Sandboxes({
  host,
  state,
  home,
  focus,
  refresh,
}: {
  host: PanelHost;
  state: State | null;
  home: PanelHome | null;
  /** the place a link opened the panel on (its key), and how many times it was opened so */
  focus: { key: string; n: number } | null;
  refresh(): void;
}) {
  const places = useMemo(() => placesOf(home), [home]);
  const machines = state?.machines || [];
  const [adding, setAdding] = useState(false);
  const [pick, setPick] = useState<Pick_>({ place: "", machine: "", folder: "" });
  const [focused, setFocused] = useState(0);
  const [error, setError] = useState("");
  const pickRef = useRef<HTMLElement>(null);

  // a link to a task: the picker on it (once a link), in sight
  if (focus && focus.n !== focused) {
    setFocused(focus.n);
    setPick((p) => ({ ...p, place: focus.key }));
  }
  useEffect(() => {
    if (focus) pickRef.current?.scrollIntoView({ block: "nearest" });
  }, [focus]);

  const act = (path: string, body: Record<string, unknown>) =>
    host
      .request(path, body)
      .then(() => {
        setError("");
        refresh();
      })
      .catch((e: unknown) => setError(errorOf(e)));

  return (
    <main className="sbx">
      <header className="sbx-head">
        <h1>Sandboxes</h1>
        <p className="sbx-lede">The machines your agents' commands can run on.</p>
        <button type="button" className="sbx-x" aria-label="Close" title="Close (Esc)" onClick={() => host.close()}>
          ×
        </button>
      </header>
      {error ? (
        <p className="sbx-error" role="alert">
          {error}
        </p>
      ) : null}
      <Picker
        innerRef={pickRef}
        places={places}
        machines={machines}
        home={home}
        pick={pick}
        setPick={setPick}
        act={act}
      />
      <section className="sbx-machines" aria-label="Machines">
        <h2>Machines</h2>
        <ul>
          {machines.map((m) => (
            <MachineRow
              key={m.name}
              m={m}
              all={machines}
              places={places}
              busy={(state?.jobs || []).some((j) => j.machine === m.name && j.state === "running")}
              runHere={() => {
                setPick((p) => ({ ...p, machine: m.name, folder: defaultFolder(m, home) }));
                pickRef.current?.scrollIntoView({ block: "nearest" });
              }}
              remove={() => act("remove", { name: m.name })}
            />
          ))}
        </ul>
        {adding ? (
          <AddForm
            machines={machines}
            close={() => setAdding(false)}
            add={(body) =>
              host
                .request("add", body)
                .then(() => {
                  setError("");
                  setAdding(false);
                  refresh();
                })
                .catch((e: unknown) => setError(errorOf(e)))
            }
          />
        ) : (
          <button type="button" className="primary sbx-add" onClick={() => setAdding(true)}>
            Add a machine
          </button>
        )}
      </section>
      <Jobs jobs={state?.jobs || []} />
    </main>
  );
}

// ---- where a task's commands run

function Picker({
  innerRef,
  places,
  machines,
  home,
  pick,
  setPick,
  act,
}: {
  innerRef: Ref<HTMLElement>;
  places: Place[];
  machines: Machine[];
  home: PanelHome | null;
  pick: Pick_;
  setPick: (f: (p: Pick_) => Pick_) => void;
  act: (path: string, body: Record<string, unknown>) => Promise<void>;
}) {
  const place = places.find((p) => p.key === pick.place) || null;
  const machine = machines.find((m) => m.name === pick.machine) || null;
  const usable = machines.filter(reachable);
  const now = place?.executor || null;
  const nowOn = now ? now.machine || LOCAL : null;
  const same = !!now && nowOn === pick.machine && (now.folder || "") === pick.folder.trim();
  const ready = !!place && !!machine && reachable(machine) && pick.folder.trim().startsWith("/") && !same;
  const groups = new Set(places.map((p) => p.group));
  const label = (p: Place) =>
    `${groups.size > 1 ? `${p.group} · ` : ""}${p.task === null ? "On its own: " : ""}${p.name}`;
  return (
    <section className="sbx-pick" ref={innerRef} aria-label="Where a task's commands run">
      <h2>Run a task's commands on a machine</h2>
      <div className="sbx-fields">
        <label>
          <span>Task</span>
          <select
            value={pick.place}
            onChange={(e) => {
              const v = e.currentTarget.value;
              setPick((p) => ({ ...p, place: v }));
            }}
          >
            <option value="">Pick a task…</option>
            {places.map((p) => (
              <option key={p.key} value={p.key}>
                {label(p)}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span>Machine</span>
          <select
            value={pick.machine}
            onChange={(e) => {
              const v = e.currentTarget.value;
              const m = machines.find((x) => x.name === v) || null;
              setPick((p) => ({ ...p, machine: v, folder: defaultFolder(m, home) }));
            }}
          >
            <option value="">Pick a machine…</option>
            {usable.map((m) => (
              <option key={m.name} value={m.name}>
                {machineShown(m)}
              </option>
            ))}
          </select>
        </label>
        <label className="sbx-wide">
          <span>Folder there</span>
          <input
            value={pick.folder}
            placeholder="/home/you/project"
            spellCheck={false}
            onChange={(e) => {
              const v = e.currentTarget.value;
              setPick((p) => ({ ...p, folder: v }));
            }}
          />
        </label>
      </div>
      {place ? (
        <p className="sbx-note">
          {`Its commands run on ${runsOn(place)} now. `}
          {machine && pick.folder.trim()
            ? same
              ? "That's where they run already."
              : `Every agent in it will run its commands and edits on ${machine.local ? "this Mac" : machine.name}, in ${pick.folder.trim()}${
                  now ? `; the executor it has now (${nowOn === LOCAL ? "this Mac" : nowOn}) is closed` : ""
                }. Agents already running switch when they next start.`
            : null}
        </p>
      ) : null}
      <div className="sbx-buttons">
        <button
          type="button"
          className="primary"
          disabled={!ready}
          onClick={() =>
            place &&
            void act("run", {
              group: place.group,
              ...(place.task !== null ? { task: place.task } : { actor: place.actor }),
              machine: pick.machine,
              folder: pick.folder.trim(),
              ...(now ? { replace: now.id } : {}),
            })
          }
        >
          Run here
        </button>
        {now ? (
          <button type="button" onClick={() => void act("back", { group: place!.group, instance: now.id })}>
            Back to this Mac
          </button>
        ) : null}
      </div>
    </section>
  );
}

// ---- a machine

function MachineRow({
  m,
  all,
  places,
  busy,
  runHere,
  remove,
}: {
  m: Machine;
  all: Machine[];
  places: Place[];
  busy: boolean;
  runHere(): void;
  remove(): void;
}) {
  const [asking, setAsking] = useState(false);
  const tasks = runningOn(places, m.name);
  const contained = all.filter((x) => x.container?.host === m.name);
  const facts: string[] = [];
  if (m.python && m.hostname) facts.push(`Python ${m.python} on ${m.hostname}`);
  if (m.container?.image) facts.push(`from ${m.container.image}`);
  if (m.copied) facts.push(`${m.copied.from} copied to ${m.copied.to}`);
  if (!m.local && m.there) facts.push(`Galaxia's folder there: ${m.there}`);
  const goes: string[] = [];
  if (tasks.length)
    goes.push(`${tasks.length === 1 ? "its task goes" : `its ${tasks.length} tasks go`} back to this Mac`);
  if (m.container) goes.push("its container is deleted");
  else if (m.copied) goes.push(`${m.copied.to} stays there`);
  if (contained.length) goes.push(`the containers on it stay (${contained.map((c) => c.name).join(", ")})`);
  return (
    <li className="sbx-machine" data-machine={m.name} data-state={m.local ? "reachable" : m.state}>
      <div className="sbx-line">
        <span
          className={`sbx-dot ${reachable(m) ? "on" : m.state === "connecting" ? "wait" : "off"}`}
          aria-hidden="true"
        />
        <span className="sbx-name">{machineShown(m)}</span>
        <span className="sbx-kind">{kindOf(m, all)}</span>
        <span className="sbx-state">{stateOf(m)}</span>
        <span className="sbx-acts">
          {reachable(m) ? (
            <button type="button" onClick={runHere}>
              Run a task here
            </button>
          ) : null}
          {m.added_here && !asking ? (
            <button type="button" disabled={busy} onClick={() => setAsking(true)}>
              Remove
            </button>
          ) : null}
        </span>
      </div>
      {facts.length ? <div className="sbx-facts">{facts.join(" · ")}</div> : null}
      {!m.local && m.why && !reachable(m) ? <div className="sbx-facts sbx-why">{m.why}</div> : null}
      {tasks.length ? (
        <div className="sbx-facts">
          Runs: {tasks.map((t) => `${t.name} (in ${t.executor?.folder || "its folder"})`).join(", ")}
        </div>
      ) : null}
      {asking ? (
        <div className="sbx-ask" role="group" aria-label={`Remove ${m.name}`}>
          <span>{`Remove ${m.name} from Galaxia${goes.length ? `? ${capital(goes.join("; "))}.` : "?"}`}</span>
          <button
            type="button"
            className="danger"
            onClick={() => {
              setAsking(false);
              remove();
            }}
          >
            Remove
          </button>
          <button type="button" onClick={() => setAsking(false)}>
            Keep it
          </button>
        </div>
      ) : null}
    </li>
  );
}
const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

// ---- adding one

function AddForm({
  machines,
  close,
  add,
}: {
  machines: Machine[];
  close(): void;
  add(body: Record<string, string>): Promise<void>;
}) {
  const [kind, setKind] = useState<Kind>("ssh");
  const [v, setV] = useState<Record<string, string>>({ host: LOCAL });
  const [sending, setSending] = useState(false);
  const set = (k: string, value: string) => setV((x) => ({ ...x, [k]: value }));
  const hosts = machines.filter((m) => reachable(m) && m.kind !== "container");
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
      className="sbx-form"
      aria-label="Add a machine"
      onSubmit={(e) => {
        e.preventDefault();
        if (needs.length || sending) return;
        setSending(true);
        void add(addBody(kind, v)).finally(() => setSending(false));
      }}
    >
      <h2>Add a machine</h2>
      <div className="sbx-kinds" role="radiogroup" aria-label="Kind">
        {KINDS.map((k) => (
          <label key={k.kind} className={kind === k.kind ? "on" : ""}>
            <input type="radio" name="kind" checked={kind === k.kind} onChange={() => setKind(k.kind)} />
            <b>{k.label}</b>
            <small>{k.about}</small>
          </label>
        ))}
      </div>
      <div className="sbx-fields">
        {field("name", "Name", { placeholder: "what Galaxia calls it" })}
        {FIELDS[kind].map((f) => field(f.key, f.label, f))}
        {kind === "container" ? (
          <label>
            <span>Runs on</span>
            <select name="host" value={v.host || LOCAL} onChange={(e) => set("host", e.currentTarget.value)}>
              {hosts.map((m) => (
                <option key={m.name} value={m.name}>
                  {machineShown(m)}
                </option>
              ))}
            </select>
          </label>
        ) : null}
        {field("folder", "Copy a folder from this Mac", {
          optional: true,
          placeholder: "~/code/project",
          hint: COPIED,
        })}
      </div>
      <details className="sbx-more">
        <summary>More</summary>
        {field("home", "Galaxia's folder there", { optional: true, placeholder: "~/.galaxia-node" })}
        {field("dest", "Copy it to", { optional: true, placeholder: "a full path there: your home folder by default" })}
      </details>
      <p className="sbx-note">
        Galaxia checks Python 3.9 or newer runs there first. It uses your own ssh keys and gcloud or Docker logins, and
        keeps no passwords.
      </p>
      <div className="sbx-buttons">
        <button type="submit" className="primary" disabled={!!needs.length || sending}>
          Add
        </button>
        <button type="button" onClick={close}>
          Cancel
        </button>
        {needs.length ? <span className="sbx-need">Needs: {needs.join(", ")}</span> : null}
      </div>
    </form>
  );
}

// ---- what the backend is doing

function Jobs({ jobs }: { jobs: Job[] }) {
  if (!jobs.length) return null;
  return (
    <section className="sbx-jobs" aria-label="Progress">
      <h2>Progress</h2>
      <ul>
        {[...jobs].reverse().map((j) => (
          <li key={j.id} className={`sbx-job ${j.state}`} data-job={j.what}>
            <div className="sbx-line">
              <b>{j.title}</b>
              <span className="sbx-state">
                {j.state === "running" ? "working…" : j.state === "done" ? "done" : "failed"}
              </span>
            </div>
            <ol>
              {j.steps.map((s, i) => (
                <li key={i} className={s.state}>
                  <span className="sbx-mark" aria-hidden="true">
                    {s.state === "done" ? "✓" : s.state === "failed" ? "✗" : "…"}
                  </span>
                  {s.text}
                  {s.said ? <span className="sbx-said"> · {s.said}</span> : null}
                </li>
              ))}
            </ol>
            {j.error ? <p className="sbx-error">{j.error}</p> : null}
          </li>
        ))}
      </ul>
    </section>
  );
}
