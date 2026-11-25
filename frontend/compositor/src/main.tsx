// The dashboard's page: its one React root, made once, in a box of its own that shows nothing (index.html's #app),
// the App drawn in it at once (app/App.tsx), which starts the page. App is imported first: it brings the page's modules
// in the order their styles cascade (app/start.ts).
import { App } from "./app/App";
import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";

const root = createRoot(document.getElementById("app")!);
flushSync(() => root.render(<App />));
