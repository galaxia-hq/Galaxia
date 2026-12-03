// What the protocol uses of its host's globals, which Node and every browser have alike -- declared as far as it is used,
// so nothing of the DOM's (or Node's) is typed here.
declare global {
  class TextEncoder {
    encode(input?: string): Uint8Array;
  }
  class TextDecoder {
    constructor(label?: string, options?: { fatal?: boolean; ignoreBOM?: boolean });
    decode(input?: Uint8Array): string;
  }
  class URLSearchParams {
    constructor(init?: string | Record<string, string>);
    set(name: string, value: string): void;
    toString(): string;
  }
  function setTimeout(fn: () => void, ms?: number): unknown;
  function clearTimeout(id: unknown): void;
  function queueMicrotask(fn: () => void): void;
  const console: { error(...data: unknown[]): void; warn(...data: unknown[]): void };
}
export {};
