// A file pasted or dropped into a message box (an image): kept in the home for the agent to read -- agents.upload,
// through the page's `galaxia`, its bytes as they are -- and its path, which the message names ([Image: <path>]).

import { galaxia } from "../../core/features";

/** The file's bytes. */
function bytesOf(f: Blob): Promise<Uint8Array> {
  if (typeof f.arrayBuffer === "function") return f.arrayBuffer().then((b) => new Uint8Array(b));
  return new Promise((done, fail) => {
    const reader = new FileReader();
    reader.onload = () => done(new Uint8Array(reader.result as ArrayBuffer));
    reader.onerror = () => fail(reader.error);
    reader.readAsArrayBuffer(f);
  });
}

/** `f` kept in the home for the agent to read: its path there. */
export async function upload(f: File): Promise<string> {
  const got = await galaxia.system.agents.upload(await bytesOf(f), { type: f.type, name: f.name });
  return (got as { path: string }).path;
}

/** How a message names an image kept for its agent. */
export const imageTag = (path: string): string => `[Image: ${path}] `;
