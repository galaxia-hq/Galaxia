// THE PAGE'S OWN PARTS AS ITS BUILD DRAWS THEM, in Node (vite.config.ts's chromeInHtml): Chrome.tsx's, as HTML, put in
// index.html where it says <!--CHROME--> -- so the browser's parser draws them before the page's script runs, as
// index.html's own markup was drawn before step 12, and the page's script finds them there (the App drawing into them:
// Live.tsx). Drawn from the components at each build: the two never part.
import { renderToStaticMarkup } from "react-dom/server";
import { Chrome } from "./Chrome";

export const render = (): string => renderToStaticMarkup(<Chrome />);
