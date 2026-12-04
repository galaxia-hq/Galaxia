// The link to the log service (DESIGN.md, step 15, section 2): the home's run/log.sock, log.json's calls (the
// generated client, log_client.gen.ts, over utils/rpc's client.ts) -- an app's events written by group, read, and
// what is written followed as it commits (`follow`: the Python platform's hub.py's LogChanges) -- connected on its
// first call, and again on the next once its connection has ended (the log service restarted).
import { RpcError } from "../../../../utils/rpc/client.ts";
import type { Feed, LogCalls } from "../../interfaces/services.ts";
import type { Home } from "../../shared/home_folder.ts";
import { LogClient } from "./log_service_client.gen.ts";

export class LogService implements LogCalls {
  readonly client: LogClient;

  constructor(home: Home) {
    this.client = LogClient.connect(home.logSocket, { connectMs: 2000 }); // (log.json names no callers)
  }

  call(op: string, args: Record<string, unknown> = {}): Promise<unknown> {
    return this.client.rpc.call(op, args);
  }

  async feed(op: string, args: Record<string, unknown> = {}): Promise<Feed> {
    const got = await this.client.rpc.call(op, args);
    if (!got || typeof got !== "object" || !(Symbol.asyncIterator in got))
      throw new RpcError("invalid", `${op} answered no feed`);
    return got as Feed;
  }

  /** Each commit's group told (`told`: null, a change of no one group's, or the feed followed again after it was
   * lost) as the log service's `follow` feed gives it -- followed again a second after it ends -> what stops it. */
  commits(told: (group: string | null) => void, say: (line: string) => void): () => void {
    let following = true;
    let feed: { cancel(): void } | null = null;
    void (async () => {
      let lost = false;
      while (following) {
        try {
          const f = await this.feed("follow", {});
          feed = f;
          if (lost) told(null);
          lost = false;
          for await (const c of f as AsyncIterable<Record<string, unknown>>) {
            if (["rows", "revived", "withdrawn"].includes(String(c.kind))) {
              const tag = c.tag && typeof c.tag === "object" ? (c.tag as Record<string, unknown>) : {};
              told(typeof tag.gatherer === "string" ? tag.gatherer : null);
            }
          }
        } catch (err) {
          if (!lost && following)
            say(`platform: the log service's feed ended (${(err as Error).message}): followed again as it answers`);
          lost = true;
        }
        if (following) await new Promise((r) => setTimeout(r, 1000));
      }
    })();
    return () => {
      following = false;
      feed?.cancel();
    };
  }

  close(): void {
    this.client.rpc.close();
  }
}
