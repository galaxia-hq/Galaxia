// The Transcript view (features/transcript/): what the page's shell asks of it.

/** A store the page follows: each change, with what it was. */
export interface Followed<T> {
  getState(): T;
  subscribe(listener: (now: T, was: T) => void): () => void;
}

export interface Transcript {
  /** what the Transcript's feed draws from now */
  txSignature(): unknown;
  /** the Transcript's notes shown */
  readonly notes: Followed<{ on: boolean }>;
}

export const transcript = {} as Transcript;
