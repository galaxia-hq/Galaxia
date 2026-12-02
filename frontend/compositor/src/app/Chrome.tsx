// THE PAGE'S OWN PARTS, as its build draws them into index.html (step 12, phase 6: server.tsx, vite.config.ts's
// chromeInHtml) -- the top bar (the logo, every actor full screen, the counts, the tabs' place, the apps' status), the
// list's column (its buttons, its grip) and the work area (its top row, the panes, the page's own pane) -- drawn by the
// browser's parser before the page's script runs, as index.html's own markup was. Static: nothing here changes once
// drawn. What does is the App's, drawn into it as the page starts (Live.tsx: the logo's title and its menu, About.tsx,
// over their store), and the features' (the layout's modules find each part by its id or class, and put what they draw
// in it: the tabs in #tab-slot, the panes beside in #panes, the Sidebar's frame in .side, ...). Imports nothing of the
// page's but its mark: the build draws it in Node.
import { LOGO } from "./logo";

/** The × of a close button. */
export const X = (
  <svg
    viewBox="0 0 16 16"
    width="16"
    height="16"
    aria-hidden="true"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.4"
    strokeLinecap="round"
  >
    <path d="M4.5 4.5l7 7M11.5 4.5l-7 7" />
  </svg>
);

/** The page's top bar, across it: its mark and name -- a click, its settings (the logo's menu: About.tsx, drawn in
 * .about-wrap once opened) -- every actor over the whole page (a button), how many actors do what, then the screen's
 * tabs (tabs.ts puts its bar in #tab-slot), the apps' status. */
function TopBar() {
  return (
    <div className="topbar" id="topbar">
      <div className="about-wrap">
        {/* its title, said as the page's state changes, and whether its menu is open: the App's (Live.tsx) */}
        <button
          className="about-btn brand-btn"
          id="about-btn"
          type="button"
          aria-expanded="false"
          aria-controls="about"
          aria-label="Settings"
          title="Settings"
        >
          <span className="brand-mark" dangerouslySetInnerHTML={{ __html: LOGO }} />
          <span className="cfg-flag" id="cfg-flag" hidden>
            No model set
          </span>
        </button>
      </div>
      <span className="top-full" id="top-full"></span>
      <div className="top-totals" id="top-totals" role="group"></div>
      <div className="tab-slot" id="tab-slot"></div>
      <div className="top-status" id="top-status" role="group" aria-label="Apps' status"></div>
    </div>
  );
}

/** The left column -- the list of actors, the Sidebar's (apps/sidebar: its frame put here, features/layout/slots.ts),
 * the page's hide button over its corner, its grips -- the hidden list's edge, and the work area: the apps' panels' top row, the panes, the
 * page's own first (its parts by id: the page's tests and the reader's own views know it by them). */
function Layout() {
  return (
    <div className="layout">
      <div className="side">
        <div className="list-top">
          <span className="list-btns" id="list-btns"></span>
        </div>
        <div
          className="side-grip"
          id="side-grip"
          role="separator"
          aria-orientation="vertical"
          title="Drag to resize · double-click to reset"
        ></div>
        {/* the folded rail's own grip (features/layout/side.ts: shown while folded) */}
        <div className="rail-grip" title="Drag to resize · double-click to reset" aria-hidden="true"></div>
      </div>
      {/* the hidden list's edge at the page's left: the pointer on it slides the list out (side.ts: while hidden) */}
      <div className="list-edge" aria-hidden="true"></div>
      <div className="work">
        {/* the well under every panel (features/layout/work.ts: shown once the work area is placed) */}
        <div className="lay-well"></div>
        <div className="top-row" id="top-row"></div>
        <div className="panes" id="panes">
          <section className="pane" id="pane-here">
            <div className="pane-top">
              <div className="pane-head" id="pane-head">
                <span className="pane-who" id="pane-who"></span>
                <div className="controls" id="controls"></div>
                <button
                  className="pane-close"
                  id="pane-close"
                  type="button"
                  title="Close this pane"
                  aria-label="Close this pane"
                >
                  {X}
                </button>
              </div>
            </div>
            <main id="main">
              <div className="empty">Loading…</div>
            </main>
          </section>
        </div>
        {/* each task's strip, each task's card, a tab's showing nothing, the bars between the panels (work.ts, place.ts:
            once placed) */}
        <div className="lay-strips"></div>
        <div className="lay-cards"></div>
        <div className="lay-empty" hidden></div>
        <div className="lay-bars"></div>
      </div>
    </div>
  );
}

/** The page's own parts, as the build draws them. */
export function Chrome() {
  return (
    <>
      <TopBar />
      <Layout />
    </>
  );
}

/** What the App draws into: each part found by what its markup gives it here (Live.tsx) -- missing, an error of the
 * page's, which every browser test fails on: the build's markup and the App's parts never part unseen. */
export function chromePart<T extends Element = HTMLElement>(selector: string): T {
  const el = document.querySelector<T>(selector);
  if (!el) throw new Error(`the page's own parts: no ${selector} in what the build drew (app/Chrome.tsx)`);
  return el;
}
