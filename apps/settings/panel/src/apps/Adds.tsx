// (1.4) What an app adds to the shared screen -- its commands and where they are offered, its badges, its top bar
// items (its manifest's contributions: the server's `adds`, in the user's words) -- as the Apps page shows it in an
// app's details and before it is installed. One part alone, for wherever the app manager is drawn.
import { said } from "./said";
import type { CatalogApp } from "./types";

export function Adds({ app }: { app: CatalogApp }) {
  const adds = said.adds(app);
  if (!adds.length) return null;
  return (
    <>
      <h3>Adds to the screen</h3>
      <ul className="ap-adds">
        {adds.map((c) => (
          <li key={c}>{c}</li>
        ))}
      </ul>
    </>
  );
}
