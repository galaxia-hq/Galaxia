// THE PAGE'S OWN PARTS, as the App draws them (step 12, phase 6): what index.html held before -- the top bar (the logo,
// its menu, every actor full screen, the counts, the tabs' place, the apps' status), the list's column (its buttons,
// its grip) and the work area (its top row, the panes, the page's own pane). The logo's menu drawn over its store
// (core/store/chrome.ts: open or not, the page's state said, the picks shown); the rest drawn once: the layout's modules
// find each part by its id or class as the page starts (after this draw: App.tsx), and put what they draw in them (the
// tabs in #tab-slot, the panes beside in #panes, the Sidebar's frame in .side, ...).
import { liveState, useChrome } from "../core/store/chrome";
import { LOGO } from "./logo";

const X = (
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

/** The logo's menu: a title and its ×; Settings (the first party app: the look, ag's settings, the apps) opened from
 * it; this page's own choices it has no call for (Chat's, the notifications'); the hook servers; the groups' and apps'
 * managers; at its foot, whether it is live and the home it shows. */
/** The page's state, said in the logo's menu: its dot green while live, amber paused, red on an error (drawn alone as it
 * changes: at each draw of the page, its clock). */
function LiveSaid() {
  const live = useChrome((s) => s.live);
  return (
    <span className="live">
      <span className="state-dot" id="state-dot-2" data-state={live ? liveState(live) : undefined}></span>
      <span id="live" role="status">
        {live}
      </span>
    </span>
  );
}

function About() {
  const about = useChrome((s) => s.about);
  const earlier = useChrome((s) => s.earlier);
  const heed = useChrome((s) => s.heed);
  const pick = (on: boolean) => (on ? "true" : "false");
  const heeds = (what: "actors" | "system", on: boolean) => (heed ? pick(heed[what] === on) : undefined);
  return (
    <div className="about" id="about" hidden={!about}>
      <div className="about-head">
        <h3>Settings</h3>
        <button className="about-x" id="about-x" type="button" title="Close (Esc)" aria-label="Close settings">
          {X}
        </button>
      </div>
      <div className="row about-open" id="open-cfg" hidden>
        <span className="cfg-note">The look, ag's model and settings, the apps</span>
        <button id="open-settings" type="button" className="primary">
          Open Settings
        </button>
      </div>
      <section className="about-sec">
        <h4 className="about-h">This page</h4>
        <div className="about-row">
          <h4>Chat's earlier turns</h4>
          <div className="views" id="chat-earlier" role="group" aria-label="Chat's earlier turns">
            <button
              type="button"
              data-earlier-pick="messages"
              title="Your messages only · click one to show the replies"
              aria-pressed={pick(earlier === "messages")}
            >
              Messages only
            </button>
            <button
              type="button"
              data-earlier-pick="whole"
              title="With the agent's replies · click a message to fold them"
              aria-pressed={pick(earlier === "whole")}
            >
              Whole
            </button>
          </div>
        </div>
        <div className="about-row col">
          <h4>Notifications</h4>
          <div
            className="views"
            id="notify-actors"
            role="group"
            aria-label="Actors waiting for you or stopped on an error"
          >
            <button
              type="button"
              data-heed="actors:on"
              title="Also notify when an actor is waiting for you or stops on an error"
              aria-pressed={heeds("actors", true)}
            >
              Actors too
            </button>
            <button
              type="button"
              data-heed="actors:off"
              title="Only app notifications"
              aria-pressed={heeds("actors", false)}
            >
              Apps only
            </button>
          </div>
          <div className="views" id="notify-system" role="group" aria-label="On this computer">
            <button
              type="button"
              data-heed="system:on"
              title="Also show a system notification when the platform isn't in front"
              aria-pressed={heeds("system", true)}
            >
              On this computer too
            </button>
            <button
              type="button"
              data-heed="system:off"
              title="Only in the platform"
              aria-pressed={heeds("system", false)}
            >
              In the platform only
            </button>
          </div>
          <div className="row" id="notify-leave"></div>
        </div>
      </section>
      <section className="about-sec">
        <h4 className="about-h">ag</h4>
        <details className="cfg-more">
          <summary>
            <span className="tw" aria-hidden="true"></span>Hook servers
          </summary>
          <div className="servers" id="servers"></div>
        </details>
      </section>
      <section className="about-sec opt">
        <h4 className="about-h">Groups and apps</h4>
        <div id="groups-cfg" hidden>
          <div className="row">
            <span className="groups-say">Who shares context with whom</span>
            <button id="manage-groups" type="button">
              Manage groups
            </button>
          </div>
        </div>
        <div id="apps-cfg" hidden>
          <div className="row">
            <span className="apps-say">See, install and uninstall apps</span>
            <button id="manage-apps" type="button">
              Manage apps
            </button>
          </div>
        </div>
      </section>
      <div className="about-foot">
        <div className="row">
          <LiveSaid />
          <button id="pause" type="button" title="Pause live updates (agents keep running)">
            Pause
          </button>
        </div>
        <div className="home" id="home"></div>
      </div>
    </div>
  );
}

/** The page's top bar, across it: its mark and name -- a click, its settings -- every actor over the whole page (a
 * button), how many actors do what, then the screen's tabs (tabs.ts puts its bar in #tab-slot), the apps' status. */
function TopBar() {
  return (
    <div className="topbar" id="topbar">
      <div className="about-wrap">
        <AboutButton />
        <About />
      </div>
      <span className="top-full" id="top-full"></span>
      <div className="top-totals" id="top-totals" role="group"></div>
      <div className="tab-slot" id="tab-slot"></div>
      <div className="top-status" id="top-status" role="group" aria-label="Apps' status"></div>
    </div>
  );
}

/** The logo, a button: the logo's menu opened and closed by it, its title the page's state. */
function AboutButton() {
  const about = useChrome((s) => s.about);
  const live = useChrome((s) => s.live);
  return (
    <button
      className="about-btn brand-btn"
      id="about-btn"
      type="button"
      aria-expanded={about ? "true" : "false"}
      aria-controls="about"
      aria-label="Settings"
      title={live ? `Settings · ${live}` : "Settings"}
    >
      <span className="brand-mark" dangerouslySetInnerHTML={{ __html: LOGO }} />
      <span className="cfg-flag" id="cfg-flag" hidden>
        No model set
      </span>
    </button>
  );
}

/** The left column -- the list of actors, the Sidebar's (apps/sidebar: its frame put here, features/layout/slots.ts),
 * the page's hide button over its corner, its grip -- and the work area: the apps' panels' top row, the panes, the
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
      </div>
      <div className="work">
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
      </div>
    </div>
  );
}

/** The page's own parts, drawn once. */
export function Chrome() {
  return (
    <>
      <TopBar />
      <Layout />
    </>
  );
}
