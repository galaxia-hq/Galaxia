// Several artifacts, one line each (ArtifactCard's `line`), in the order given -- the session's, the latest said first
// (the view's `artifacts`): below the conversation, and in Details.
//
//   <ArtifactList artifacts={viewOf(key)?.artifacts ?? []} actor={key} empty={...} />
import type { ReactNode } from "react";
import type { Artifact } from "../types";
import { ArtifactCard } from "./ArtifactCard";

/** Several artifacts, one line each, in the order given; `empty`, what shows where there are none (default: nothing).
 * `actor`: the actor whose they are (ArtifactCard's). */
export function ArtifactList({
  artifacts,
  actor = null,
  empty = null,
}: {
  artifacts: Artifact[];
  actor?: string | null;
  empty?: ReactNode;
}) {
  if (!artifacts.length) return <>{empty}</>;
  return (
    <ul className="art-list">
      {artifacts.map((a) => (
        <li key={a.key}>
          <ArtifactCard a={a} line actor={actor} />
        </li>
      ))}
    </ul>
  );
}
