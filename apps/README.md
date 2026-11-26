# Galaxia's first party apps

The apps Galaxia ships with itself (DESIGN.md, "The end: Galaxia as a platform, a compositor and apps"): Chat, the
Sidebar, Monitor, Groups, the Launcher, Notifications and Settings, as each moves out of the page. Here now: Groups
(`groups/`: Manage groups, in the overlay slot -- its panel in `groups/panel/`, a package of the front end's workspace
built into `groups/panel/dist/`), and Chat's backend (`chat/backend/`; Chat itself, every agent's pane, still the page's).

Each is a folder of its own, `apps/<name>/`, as any app is: its manifest (`app.toml`), its panel, and -- Chat -- its
backend. What sets them apart is where they are, nothing in them: an app read from its folder here is *first party*
(the installer's `finding.SHIPPED` and `first_party`, which galaxia_interface's `capabilities.first_party` decides), the only
kind that may ask a capability of the system tier (`chat`, `home`, `organize`, `layout`, `config`, `manage_apps`,
`notifications`, `contributions`) -- versioned with Galaxia itself, so built and tested in this repository -- or draw in
one of the screen's own places, its `[panel] slot` (`side`, `overlay`, `corner`, `new_tab`). Every home has them, and
none can be uninstalled. One with no panel of its own yet (Chat's backend alone) is not found here: installed by what
wants it, as its tests do.

An app any home may install or not belongs in a repository of its own (github.com/szeighami/galaxia-<app>), listed by
Galaxia's index (`application_layer/installer/index.toml`), never here. A test that needs a first party app puts its
folder in one `GALAXIA_FIRST_PARTY_APPS` names, never here.

A wheel ships this folder inside the package (`application_layer/installer/apps/`, setup.py's build), where the
installer finds it once installed.

An app here whose backend is written in TypeScript keeps it as a package of the front end's workspace,
`apps/<name>/backend/` (listed in pnpm-workspace.yaml; laid out as tests/apps/memo is), its manifest's command `node
backend/dist/backend.mjs`. Its `build` runs with the page's (application_layer/server/page_build.py): `ag dashboard` in
a checkout builds it when it is missing or older than its source, and a wheel's build before it copies this folder in --
so the wheel carries it built, and its `node_modules` stay behind. Chat's is the first (apps/chat/backend). So with a
panel built (Vite, as the page is): `apps/<name>/panel/`, a package too, built into its `dist/`, which its manifest's
`[panel] entry` names -- Groups' (apps/groups/panel).
