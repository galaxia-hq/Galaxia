// The page's theme, as a slice of the store, so a view in React can follow it: the one picked (light, dark, or the
// system's) and the one shown. The page's look (features/layout/page-look.ts) picks it and tells the page (the window's
// "ag-theme" event) as before; the App sets the one shown on the page (data-theme: app/Theme.tsx).
import { create } from "zustand";

export type ThemePick = "system" | "light" | "dark";

export interface ThemeState {
  pick: ThemePick;
  shown: "light" | "dark";
}

export const useTheme = create<ThemeState>()(() => ({ pick: "system", shown: "dark" }));
