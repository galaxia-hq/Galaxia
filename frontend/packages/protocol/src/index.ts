// The protocol's core (DESIGN.md, "The end": packages/protocol), environment-neutral: no DOM, nothing of Node's -- the
// panel kit, the page and (step 15) a server in TypeScript alike build on it.
export { bindArgs, apiPath, handlerArgs, handlerKey, toolResult } from "./args.ts";
export { BYTES, namesBytes, pack, unpack } from "./bytes.ts";
export {
  CARRIED,
  check,
  checkArguments,
  CONTEXT_TYPES,
  HOST_RECORDS,
  installRefusal,
  LIMITS,
  mayInsert,
  mayRead,
  SYSTEM_SLOTS,
  type CheckedManifest,
} from "./capabilities.ts";
export {
  CALLS,
  camel,
  compatible,
  definitionName,
  HANDLERS,
  major,
  PROTOCOL,
  SYSTEM,
  TYPED,
  type CallDef,
  type HandlerDef,
  type TypedCall,
} from "./definition.ts";
export { failed, failure, KIND_OF_STATUS, KINDS, type GalaxiaError } from "./errors.ts";
export { FrameReader, frameBytes, NO_DATA, type Frame } from "./frames.ts";
export { applyHomePatch, HOME, kindsTable, PatchError, type HomeChange } from "./home-patch.ts";
export { Connection, RETRY, type ConnectionOptions, type SocketLike } from "./connection.ts";
export { bindCall, bindParts, follow, tell, type Reopening } from "./object.ts";
export { MARK, OPS, PAGE_WAIT, PageCalls, PUSHES, type FromPage, type Push, type ToPage } from "./page.ts";
export { Peer, Streamed, type Incoming, type Message, type PeerOptions, type StreamTo } from "./peer.ts";
export { factsOf, holds, parseWhen, WHEN_MAX, type Value, type When } from "./when.ts";
export { makeHeldStream, makeStream, raiseApart, type GalaxiaStream, type StreamStart } from "./stream.ts";
