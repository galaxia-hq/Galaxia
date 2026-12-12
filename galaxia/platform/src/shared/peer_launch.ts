// Launches on another Galaxia of this data server use its platform and local start handlers.
import { AppError } from "../interfaces/dispatch.ts";
import type { AgentCalls } from "../interfaces/services.ts";
import type { Store } from "./store.ts";

type Row = Record<string, unknown>;
type Operation = "agents.create" | "apps.open" | "apps.start";

interface Peer {
  id: string;
  name: string;
  machine: string;
  up: boolean | null;
}

interface Router {
  own: string | null;
  list: readonly Peer[];
  waitReady(): Promise<void>;
  ask(to: string, op: string, args: Row): Promise<unknown>;
  serve(op: string, fn: (from: string, args: Row) => Promise<unknown>): void;
}

export const PEER_PREFIX = "galaxia:";

export class PeerLaunch {
  private readonly router: Router;
  private readonly agents: AgentCalls;
  private readonly replica: Store | null;

  constructor(router: Router, agents: AgentCalls, replica: Store | null) {
    this.router = router;
    this.agents = agents;
    this.replica = replica;
  }

  choices(): readonly Peer[] {
    return this.router.list
      .filter((peer) => peer.id !== this.router.own)
      .map(({ id, name, machine, up }) => ({ id, name, machine, up }));
  }

  async ask(operation: Operation, input: Row, refresh?: () => Promise<void> | undefined): Promise<Row | null> {
    if (typeof input.machine !== "string" || !input.machine.startsWith(PEER_PREFIX)) return null;
    await this.router.waitReady();
    const id = input.machine.slice(PEER_PREFIX.length);
    const peer = this.choices().find((choice) => choice.id === id);
    if (!peer) throw new AppError("That Galaxia is no longer a client of this data server.", 404);
    if (peer.up !== true) throw new AppError(`${peer.name} is not running.`, 503);
    if (input.commands_on) throw new AppError("The agent and its commands run on the same Galaxia for this launch.");
    const group = String(input[operation === "apps.start" ? "group" : "gatherer"] ?? "").trim();
    if (!this.allows(group, !!input.alone)) throw new AppError("Choose a group shared with this Galaxia.", 403);
    const args = { ...input };
    delete args.machine;
    if (operation === "agents.create" && args.folder) args.cwd = args.folder;
    if (operation === "agents.create") delete args.folder;
    const result = await this.router.ask(id, operation, args);
    if (!result || typeof result !== "object")
      throw new AppError(`${peer.name} did not return the launch result.`, 502);
    await refresh?.();
    return result as Row;
  }

  serve(operation: Operation, start: (input: Row) => Promise<unknown>, flush?: () => Promise<void>): void {
    this.router.serve(operation, async (_from, input) => {
      // The server router authenticates the sending instance before it delivers the request.
      if (input.machine || input.commands_on) throw new AppError("Choose one Galaxia for this launch.");
      const key = operation === "apps.start" ? "group" : "gatherer";
      const group = String(input[key] ?? "").trim();
      const groups = (await this.agents.call("group_names", {})) as string[];
      if (!groups.includes(group) || !this.allows(group, !!input.alone))
        throw new AppError(`That launch needs a group shared with this Galaxia (selected: ${group || "none"}).`, 403);
      const result = await start({ ...input, [key]: group });
      await flush?.();
      return result;
    });
  }

  private allows(group: string, alone: boolean): boolean {
    return (
      this.replica?.reading((db) => {
        if (!db?.prepare("SELECT name FROM sqlite_master WHERE name = '_db_copy'").get()) return false;
        if (db.prepare("SELECT scope FROM _db_copy").get()?.scope === "whole") return true;
        // A filtered copy cannot see a new private group. Its shared settings contain only the groups it can see.
        return !alone && !!db.prepare("SELECT 1 FROM shared_settings WHERE name = ?").get(`group/${group}`);
      }) ?? true
    );
  }
}
