# Galaxia's first party apps

The apps Galaxia ships with itself (DESIGN.md, "The end: Galaxia as a platform, a compositor and apps"): Chat, the
Sidebar, Monitor, Groups, the Launcher, Notifications and Settings, as each moves out of the page: here so far, Chat's
backend (apps/chat) and Notifications (apps/notifications: what wants the reader, in the screen's corner).

Each is a folder of its own, `apps/<name>/`, as any app is: its manifest (`app.toml`), its panel, and -- Chat -- its
backend. What sets them apart is where they are, nothing in them: an app read from its folder here is *first party*
(the installer's `finding.SHIPPED` and `first_party`, which galaxia_interface's `capabilities.first_party` decides), the only
kind that may ask a capability of the system tier (`chat`, `home`, `organize`, `layout`, `config`, `manage_apps`,
`notifications`, `contributions`) -- versioned with Galaxia itself, so built and tested in this repository -- or draw in
one of the screen's own places, its `[panel] slot` (`side`, `overlay`, `corner`, `new_tab`). Every home has them, and
none can be uninstalled.

An app any home may install or not belongs in a repository of its own (github.com/szeighami/galaxia-<app>), listed by
Galaxia's index (`application_layer/installer/index.toml`), never here. A test that needs a first party app puts its
folder in one `GALAXIA_FIRST_PARTY_APPS` names, never here.

A wheel ships this folder inside the package (`application_layer/installer/apps/`, setup.py's build), where the
installer finds it once installed.

An app here whose backend is written in TypeScript keeps it as a package of the front end's workspace,
`apps/<name>/backend/` (listed in pnpm-workspace.yaml; laid out as tests/apps/memo is), its manifest's command `node
backend/dist/backend.mjs`. Its `build` runs with the page's (application_layer/server/page_build.py): `ag dashboard` in
a checkout builds it when it is missing or older than its source, and a wheel's build before it copies this folder in --
so the wheel carries it built, and its `node_modules` stay behind. Chat's is the first (apps/chat/backend).

An app's panel here is a package of the workspace too, `apps/<name>/panel/` (Vite, React; on @galaxia/kit, @galaxia/ui,
@galaxia/tokens and @galaxia/protocol alone -- never the compositor's own modules: the lint's boundaries), built into its
`dist/`, which its manifest's `[panel] entry` names (`panel/dist/index.html`), with the page (page_build.py's `panels`,
as a backend is: `dist/` not kept in git, `node_modules` not shipped). Notifications' is the first.
