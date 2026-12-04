// A stream answered to an app's backend (the gate's Streamed: an answer of any part) as the apps' protocol sends it --
// @galaxia/protocol's Peer knows its own Streamed alone, and would send any other as a value.
import { Streamed as PeerStreamed } from "@galaxia/protocol";
import { Streamed } from "../../interfaces/dispatch.ts";

/** A call's answer as the protocol's Peer sends it to the backend that made it: the gate's stream the protocol's (its
 * items as each comes, an item's failure `failed`'s), any other answer as it is. */
export function peerAnswer(got: unknown, failed: (err: unknown) => unknown): unknown {
  if (!(got instanceof Streamed)) return got;
  const items = got.items;
  return new PeerStreamed(
    (async function* () {
      try {
        yield* items;
      } catch (err) {
        throw failed(err);
      }
    })(),
    got.cancel ?? null,
  );
}
