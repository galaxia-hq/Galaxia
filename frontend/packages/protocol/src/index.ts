// The protocol's core (DESIGN.md, "The end": packages/protocol), environment-neutral: no DOM, nothing of Node's -- the
// panel kit, the page and (step 15) a server in TypeScript alike build on it.
export { bindArgs, apiPath, handlerArgs, handlerKey, toolResult } from "./args.ts";
export { BYTES, namesBytes, pack, unpack } from "./bytes.ts";
export {
  CALLS,
  camel,
  compatible,
  definitionName,
  HANDLERS,
  major,
  PROTOCOL,
  SYSTEM,
  type CallDef,
  type HandlerDef,
} from "./definition.ts";
export { failed, failure, KIND_OF_STATUS, KINDS, type GalaxiaError } from "./errors.ts";
export { FrameReader, frameBytes, NO_DATA, type Frame } from "./frames.ts";
export { MARK, OPS, PAGE_WAIT, PageCalls, PUSHES, type FromPage, type Push, type ToPage } from "./page.ts";
export { Peer, type Message, type PeerOptions, type StreamTo } from "./peer.ts";
export { makeStream, raiseApart, type GalaxiaStream, type StreamStart } from "./stream.ts";
