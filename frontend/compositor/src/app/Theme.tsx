// THE PAGE'S THEME, as the App provides it: the one shown (core/store/theme.ts: light or dark, the picked one or the
// system's) set on the page (its root's data-theme, which the stylesheets and the panels' frames read), as it changes.
import { useLayoutEffect, type ReactNode } from "react";
import { useTheme } from "../core/store/theme";

export function Theme({ children }: { children: ReactNode }) {
  const shown = useTheme((s) => s.shown);
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = shown;
  }, [shown]);
  return children;
}
