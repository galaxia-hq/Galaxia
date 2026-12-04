// A start box's own page (list/start-popup.ts): the Sidebar's popup "start", this app's page again in a frame the page
// places below the button it hangs from. No connection of its own: what it draws comes from the panel that opened it
// (StartBoxWire), and a harness chosen goes back with the directory typed (StartBoxSaid) -- the panel starts it, and
// says it is starting, or why it did not (StartBoxTold). Its directory box takes the keys as it opens; the folders its
// group's actors work in a click away under it (the box given that one); a click on a harness starts it there, Enter
// the one the box says; none typed, it asks which. Esc is the page's, which closes it.
import type { GalaxiaPopupSelf } from "@galaxia/kit/galaxia";
import { useRef, useState } from "react";
import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import { lastPart } from "@galaxia/ui/start-rules";
import type { ExecutorBoxSaid, ExecutorBoxWire, StartBoxSaid, StartBoxTold, StartBoxWire } from "../list/card-wire";
import { takeKeys } from "./keys";

const Mark = ({ html }: { html: string }) => (
  <span style={{ display: "contents" }} dangerouslySetInnerHTML={{ __html: html }} />
);

function Box({ w, told, go }: { w: StartBoxWire; told: StartBoxTold; go: (said: StartBoxSaid) => void }) {
  const [value, setValue] = useState(w.dir);
  // what it says: what it asked (no directory typed), else why the panel's last try failed -- till something is typed
  const [asked, setAsked] = useState("");
  const [cleared, setCleared] = useState<StartBoxTold | null>(null);
  const err = asked || (cleared === told ? "" : told.error);
  const setErr = (why: string) => {
    setAsked(why);
    setCleared(told);
  };
  const input = useRef<HTMLInputElement>(null);
  const start = (harness: string) => {
    const dir = value.trim();
    if (!dir) {
      setErr(w.ask);
      input.current?.focus();
      return;
    }
    go({ go: { harness, dir } });
  };
  const pick = (d: string) => {
    flushSync(() => {
      setValue(d);
      setErr("");
    });
    input.current?.focus();
    input.current?.setSelectionRange(d.length, d.length);
  };
  return (
    <>
      <div className="head">{w.title}</div>
      {w.alone ? <div className="note">Shares context with no group.</div> : null}
      <label>
        {w.label}
        <input
          ref={input}
          type="text"
          value={value}
          spellCheck={false}
          aria-label={w.label}
          placeholder={w.placeholder}
          onChange={(ev) => {
            setValue(ev.target.value);
            setErr("");
          }}
          onKeyDown={(ev) => {
            if (ev.key !== "Enter") return;
            ev.preventDefault();
            start(w.enter);
          }}
        />
      </label>
      {w.picks.length ? (
        <div className="folders">
          <div className="lbl">{w.picksLabel}</div>
          {w.picks.map((d) => (
            <button key={d} type="button" title={d} onClick={() => pick(d)}>
              <span className="nm">{lastPart(d)}</span>
              <span className="at">{d}</span>
            </button>
          ))}
        </div>
      ) : null}
      <div>{w.runOn}</div>
      <div className="on">
        {w.hs.map((h) => (
          <button key={h.value} type="button" className="go" disabled={told.busy} onClick={() => start(h.value)}>
            <Mark html={h.html} />
            {h.name}
          </button>
        ))}
      </div>
      <div className="err" role="alert">
        {err}
      </div>
    </>
  );
}

/** (step 25.3) The picker of where an agent's executor runs: its machines, This Mac first, the one picked marked (each
 * its state, and "now" where its executor is), then the folder there -- offered per machine, as typed kept per
 * machine -- then Move (Enter too); none typed, it asks which. */
function ExecutorBox({ w, told, go }: { w: ExecutorBoxWire; told: StartBoxTold; go: (said: ExecutorBoxSaid) => void }) {
  const [machine, setMachine] = useState(w.machine);
  const [folders, setFolders] = useState<Record<string, string>>(() =>
    Object.fromEntries(w.machines.map((m) => [m.name, m.folder])),
  );
  const [asked, setAsked] = useState("");
  const [cleared, setCleared] = useState<StartBoxTold | null>(null);
  const err = asked || (cleared === told ? "" : told.error);
  const setErr = (why: string) => {
    setAsked(why);
    setCleared(told);
  };
  const input = useRef<HTMLInputElement>(null);
  const on = w.machines.find((m) => m.name === machine);
  const folder = folders[machine] ?? "";
  const move = () => {
    if (!folder.trim()) {
      setErr(`Which folder on ${on?.label || machine}?`);
      input.current?.focus();
      return;
    }
    go({ move: { machine, folder: folder.trim() } });
  };
  return (
    <>
      <div className="head">{w.title}</div>
      <div className="folders machines" role="radiogroup" aria-label="Machine">
        <div className="lbl">Machine</div>
        {w.machines.map((m) => (
          <button
            key={m.name}
            type="button"
            role="radio"
            aria-checked={m.name === machine}
            data-machine={m.name}
            onClick={() => {
              setMachine(m.name);
              setErr("");
              input.current?.focus();
            }}
          >
            <span className="nm">{m.label}</span>
            <span className="at">{[m.now ? "now" : "", m.trouble].filter(Boolean).join(" · ")}</span>
          </button>
        ))}
      </div>
      <label>
        {`Folder on ${on?.label || machine}`}
        <input
          ref={input}
          type="text"
          value={folder}
          spellCheck={false}
          aria-label="Folder"
          placeholder="/a/full/path, or ~/a/folder"
          onChange={(ev) => {
            setFolders({ ...folders, [machine]: ev.target.value });
            setErr("");
          }}
          onKeyDown={(ev) => {
            if (ev.key !== "Enter") return;
            ev.preventDefault();
            move();
          }}
        />
      </label>
      <div className="on">
        <button type="button" className="go move" disabled={told.busy} onClick={move}>
          {told.busy ? "Moving…" : "Move"}
        </button>
      </div>
      <div className="err" role="alert">
        {err}
      </div>
    </>
  );
}

/** The box drawn from what the panel hands it, its word since (starting, why not) drawn in it; a harness chosen handed
 * back. */
export function startBox(popup: GalaxiaPopupSelf): void {
  const node = document.createElement("div");
  node.className = "start-box popup";
  node.setAttribute("role", "dialog");
  document.body.prepend(node);
  const root = createRoot(node);
  let wire: StartBoxWire | ExecutorBoxWire | null = null,
    told: StartBoxTold = { busy: false, error: "" },
    n = 0;
  const go = (said: StartBoxSaid | ExecutorBoxSaid) => popup.post(said);
  popup.onMessage((m) => {
    const first = !wire;
    if (m && typeof m === "object" && "title" in m) {
      wire = m as StartBoxWire | ExecutorBoxWire;
      told = { busy: false, error: wire.error };
      n++;
    } else told = { ...(m as StartBoxTold) };
    if (!wire) return;
    const w = wire;
    node.setAttribute("aria-label", w.title);
    node.classList.toggle("alone-box", "alone" in w && w.alone);
    node.classList.toggle("executor-box", "kind" in w);
    flushSync(() =>
      root.render(
        "kind" in w ? <ExecutorBox key={n} w={w} told={told} go={go} /> : <Box key={n} w={w} told={told} go={go} />,
      ),
    );
    if (first) takeKeys(() => node.querySelector<HTMLInputElement>("input")); // the keys asked of the page, its box given them
  });
}
