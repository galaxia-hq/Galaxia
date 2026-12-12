import { useState } from "react";
import { Asking, field } from "./GalaxiaActions";
import type { InstanceRow } from "./galaxias";
import { nameOf, reachable } from "./model";
import type { StartAsk } from "./store";
import { LOCAL, type Machine } from "./types";

const direct = (m: Machine) => !m.local && m.listed && !m.dialed && reachable(m);

export function FullClientForm({ server, all, replace }: { server: InstanceRow; all: Machine[]; replace?: string }) {
  const choices = all.filter((m) => direct(m) && m.name !== server.machine && (!replace || m.name === replace));
  const [open, setOpen] = useState(false);
  const [machine, setMachine] = useState("");
  const [alias, setAlias] = useState(server.here ? "" : server.machine);
  const [name, setName] = useState(replace ? replace + "-full" : "");
  const [reach, setReach] = useState("");
  const [folder, setFolder] = useState("");
  const picked = choices.find((m) => m.name === machine) ?? choices[0];
  const label = replace ? "Upgrade to full client…" : "Add a full client…";
  if (!picked || !server.path || !server.id) return null;
  if (!open)
    return (
      <button type="button" className="mc-btn" onClick={() => setOpen(true)}>
        {label}
      </button>
    );
  const clientName = name || picked.name + "-full";
  const clientFolder = folder || (alias ? "~/.galaxia-clients/" + alias : "");
  return (
    <Asking
      label={label}
      confirm={replace ? "Upgrade" : "Connect client"}
      all={all}
      close={() => setOpen(false)}
      ask={() => ({
        what: "client-connect",
        machine: picked.name,
        path: server.path ?? "",
        folder: clientFolder,
        client: {
          id: server.id ?? "",
          server: alias.trim(),
          name: clientName.trim(),
          reach: reach.trim(),
          replace: !!replace,
        },
      })}
      fields={
        <>
          {replace ? (
            <span>After the full client connects, existing work can finish on the old connection.</span>
          ) : null}
          <label className="mc-field">
            <span>Client machine</span>
            <select value={picked.name} onChange={(e) => setMachine(e.currentTarget.value)}>
              {choices.map((m) => (
                <option key={m.name} value={m.name}>
                  {nameOf(m)}
                </option>
              ))}
            </select>
          </label>
          {field("server", "Server alias on the client", alias, setAlias)}
          {field("reach", "Command to reach the server from the client", reach, setReach)}
          {field("name", "Client name on the server", clientName, setName)}
          {field("folder", "Client folder", clientFolder, setFolder)}
          <span>
            Use a command that runs Python on the server, such as <code>ssh server python3</code>.
          </span>
        </>
      }
    />
  );
}

type ClientAction = Extract<StartAsk["what"], "client-upgrade" | "client-disconnect" | "client-unlist">;

const actionWords: Record<ClientAction, { label: string; impact: string }> = {
  "client-upgrade": { label: "Enable window", impact: "Reconnects this client with a window onto its Galaxia." },
  "client-disconnect": {
    label: "Disconnect",
    impact:
      "Ends this client’s server workloads and keeps its files. The result reports whether its server registration was cleared.",
  },
  "client-unlist": {
    label: "Remove registration",
    impact: "Removes the server’s connection. The client process and its files stay on its machine.",
  },
};

export function ClientLifecycle({ r, all }: { r: InstanceRow; all: Machine[] }) {
  const [action, setAction] = useState<ClientAction | null>(null);
  const managed = r.what === "client" && (r.here || all.some((m) => m.name === r.machine && direct(m)));
  if (!r.path || (!r.registration && !(managed && r.clientAlias))) return null;
  const actions: ClientAction[] = r.registration ? ["client-unlist"] : [];
  if (managed && r.clientAlias) {
    if (r.noWindow && r.running) actions.push("client-upgrade");
    if (r.running) actions.push("client-disconnect");
  }
  if (action && actions.includes(action)) {
    const { label, impact } = actionWords[action];
    return (
      <Asking
        label={label}
        confirm={label}
        all={all}
        close={() => setAction(null)}
        ask={() => ({
          what: action,
          machine: r.here ? LOCAL : r.machine,
          path: action === "client-unlist" ? r.registration : (r.path ?? undefined),
          folder: r.clientAlias,
        })}
        fields={<span>{impact}</span>}
      />
    );
  }
  return (
    <>
      {actions.map((a) => (
        <button key={a} type="button" className="mc-btn" onClick={() => setAction(a)}>
          {actionWords[a].label}…
        </button>
      ))}
    </>
  );
}
