// Each test file's own React root for what the page's mounts draw (core/ui/mounts.tsx): in the page, the App renders
// them (app/App.tsx); a test draws a feature's part without the App, so this root renders them for it.
import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import { Mounts } from "./core/ui/mounts";

const root = createRoot(document.createElement("div"));
flushSync(() => root.render(<Mounts />));
