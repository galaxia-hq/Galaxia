// WHAT THE APP DRAWS INTO THE PAGE'S OWN PARTS (Chrome.tsx, which the build drew into index.html: the parser drew them,
// and they are kept as drawn -- adopted, not drawn again), over their store (core/store/chrome.ts): the logo's title,
// the page's state said, and whether its menu is open; "No model set" by it; and the logo's menu itself (About.tsx),
// drawn into the top bar's .about-wrap once first opened -- shown or hidden from then on. Each part found by what the
// build's markup gives it (chromePart): one missing is an error of the page's.
import { useLayoutEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useChrome } from "../core/store/chrome";
import { About } from "./About";
import { chromePart } from "./Chrome";

export function Live() {
  const about = useChrome((s) => s.about);
  const live = useChrome((s) => s.live);
  const noModel = useChrome((s) => s.noModel);
  useLayoutEffect(() => {
    const button = chromePart<HTMLButtonElement>("#about-btn");
    button.title = live ? `Settings · ${live}` : "Settings";
    button.setAttribute("aria-expanded", about ? "true" : "false");
  }, [about, live]);
  useLayoutEffect(() => {
    chromePart("#cfg-flag").hidden = !noModel;
  }, [noModel]);
  // the menu drawn once first opened, and kept: hidden while closed
  const [drawn, setDrawn] = useState(about);
  if (about && !drawn) setDrawn(true);
  return drawn ? createPortal(<About />, chromePart(".about-wrap")) : null;
}
