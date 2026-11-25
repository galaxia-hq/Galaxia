// What the Transcript does for the page's shell (core/features/transcript.ts): filled as the page starts
// (app/start.ts), before any feature starts.
import { provide, transcript } from "../../core/features";
import { txSignature, useTxFeed } from "./data";
import { useNotes } from "./TranscriptView";

export function provideTranscript(): void {
  provide(transcript, { txSignature: () => txSignature(useTxFeed.getState().feed), notes: useNotes });
}
