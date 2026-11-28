// Each test file's own React root for what the panel's mounts draw (page/mounts.tsx): in the panel, its root renders
// them (main.tsx); a test draws a part of the list without it, so this root renders them for it.
import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import { Mounts } from "./page/mounts";

const root = createRoot(document.createElement("div"));
flushSync(() => root.render(<Mounts />));
