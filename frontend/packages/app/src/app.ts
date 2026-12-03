// An app's backend, written with the `galaxia` object: a plain program that connects, registers its handlers on the
// object, and runs -- over its stdin and stdout, as the platform starts it (its manifest's command: `node <its built
// file>`). As galaxia_app's app.py is a Python one's.
//
//   const galaxia = await connect();      the hello; every later connect() gives the same object
//   setup(galaxia);                       its handlers registered (a test gives FakeGalaxia's object to the same)
//   await galaxia.run();                  served until the platform closes the connection; then its cleanup
//
// A process the platform starts is marked (GALAXIA_APP): importing @galaxia/app there takes the protocol's stdin and
// stdout at once (stdio.ts), so what is printed lands in its log; its children inherit neither the pipes nor the mark.
// connect() in a process the platform did not start rejects (kind "not_started"): test it with FakeGalaxia instead.
import { compatible, type Message } from "@galaxia/protocol";
import type { Readable, Writable } from "node:stream";
import { PROTOCOL } from "./calls.gen.ts";
import { GalaxiaError, Invalid, Refused } from "./errors.ts";
import { makeGalaxia, makeHere } from "./object.ts";
import { Pipe } from "./pipe.ts";
import { Session } from "./session.ts";
import { heldClock, NAME_ENV, startedName, takeStdio } from "./stdio.ts";
import type { Galaxia } from "./types.ts";

export const VERSION = "0.1.0";
/** What its hello says it is. */
export const LIBRARY = `@galaxia/app ${VERSION}`;

/** Why a side speaking `mine` can't work with one speaking `theirs`, in the words both sides say; null: they can. */
export function refusal(mine: string, theirs: unknown, who: string, me: string): string | null {
  if (theirs && compatible(mine, theirs)) return null;
  return (
    `${who} speaks Galaxia's app protocol ${String(theirs || "(none)")} and ${me} speaks ${mine}: a different major ` +
    `version, so they refuse each other. Update whichever is older (the platform, or the app's @galaxia/app).`
  );
}

/** A Session over `input` and `output`, app `name`'s: the hellos (the app's first), then the object made. Refused: the
 * platform refused it, or speaks another major; Gone: it ended before its hello. */
export async function connectOver(input: Readable, output: Writable, name: string): Promise<Session> {
  const pipe = new Pipe(input, output, `${name}'s connection to Galaxia`);
  // `reattach`: it takes the platform attaching it again mid-session (session.ts), said again as its answer to one
  const mine = { protocol: PROTOCOL, app: name, library: LIBRARY, reattach: true };
  pipe.send({ hello: mine });
  const first: Message | null = await pipe.first();
  if (!first) throw new GalaxiaError(`${name}: Galaxia ended before saying hello (${pipe.why})`, "gone");
  const hello = first.hello as Record<string, unknown> | undefined;
  if (!hello || typeof hello !== "object") {
    pipe.close("its first message was not a hello");
    throw new Invalid(`${name}: Galaxia's first message was not a hello: ${JSON.stringify(first).slice(0, 200)}`);
  }
  const said = (hello.refused as string) || refusal(PROTOCOL, hello.protocol, "Galaxia", name);
  if (said) {
    pipe.close(said);
    throw new Refused(String(said));
  }
  const session = new Session(name, pipe, hello, mine, (theirs) => refusal(PROTOCOL, theirs.protocol, "Galaxia", name));
  session.makeHere = (i) => makeHere(session, i);
  session.galaxia = makeGalaxia(session);
  return session;
}

let connected: Promise<Galaxia> | null = null;

/** This process's `galaxia` object: the first call says hello to the platform over the process's stdin and stdout;
 * every later one gives the same object. Its handlers are served once the program says `galaxia.run()`. Rejected (kind
 * "not_started"): a process the platform did not start. The platform refusing it (another major): said on stderr, and
 * the process ends (exit status 3); its input ending before its hello: exit status 1. */
export function connect(): Promise<Galaxia> {
  connected ||= (async () => {
    const name = startedName();
    if (!name)
      throw new GalaxiaError(
        "not started by Galaxia: run it from the platform, or test it with @galaxia/app/testing (FakeGalaxia)",
        "not_started",
      );
    const { input, output } = takeStdio();
    heldClock();
    try {
      return (await connectOver(input, output, name)).galaxia;
    } catch (e) {
      console.error(`${name}: ${(e as Error).message}`);
      process.exit(e instanceof Refused ? 3 : 1);
    }
  })();
  return connected;
}

// In a process the platform started, the protocol's pipes are taken as the SDK is first imported (the module's doc).
if (process.env[NAME_ENV]) {
  takeStdio();
  heldClock();
}
