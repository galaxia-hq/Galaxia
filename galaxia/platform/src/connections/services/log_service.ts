// The link to the log service (DESIGN.md, step 15, section 2): the home's run/log.sock, log.json's calls (the
// generated client, log_client.gen.ts, over utils/rpc's client.ts) -- an app's events written by group, read, and
// what is written followed as it commits (`follow`: the Python platform's hub.py's LogChanges) -- connected on its
// first call, and again on the next once its connection has ended (the log service restarted).
import { RpcError } from "../../../../utils/rpc/client.ts";
import type { Feed, LogCalls } from "../../protocols/services.ts";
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

  close(): void {
    this.client.rpc.close();
  }
}
