# Galaxia's first party apps

The apps Galaxia ships with itself (DESIGN.md, "The end: Galaxia as a platform, a compositor and apps"): Chat, the
Sidebar, Monitor, Groups, the Launcher, Notifications and Settings, as each moves out of the page. Here now:

- `settings/` -- Settings: ag's settings (config.toml), the page's look and the app manager, in a panel the page opens
  from its logo's menu (its manifest's [[links]]: a place in it).

Each is a folder of its own, `apps/<name>/`, as any app is: its manifest (`app.toml`), its panel, and -- Chat -- its
backend. A panel is a package of the front end's workspace (`apps/<name>/panel/`, pnpm-workspace.yaml): its source in
`src/`, built (vite) into `dist/` -- which its manifest's `[panel] entry` names, built with the page
(application_layer/server/page_build.py's `panels()`), never committed -- linted, typechecked and tested with the
workspace, on the workspace's packages alone (@galaxia/kit, ui, tokens, protocol). Galaxia finds them last
(the installer's finding.py: none is taken over by an app of the same name); none can be uninstalled; the page keeps
them out of its menus of apps and its list's rows (the listing's `first_party`), and agents are told of one only if it
gives them something (a tool, instructions: tool_gateway.py's `on`). What sets them apart is where they are, nothing in them: an app read from its folder here is *first party*
(the installer's `finding.SHIPPED` and `first_party`, which galaxia_interface's `capabilities.first_party` decides), the only
kind that may ask a capability of the system tier (`chat`, `home`, `organize`, `layout`, `config`, `manage_apps`,
`notifications`) -- versioned with Galaxia itself, so built and tested in
this repository. Every home has them, and none can be uninstalled.

An app any home may install or not belongs in a repository of its own (github.com/szeighami/galaxia-<app>), listed by
Galaxia's index (`application_layer/installer/index.toml`), never here. A test that needs a first party app puts its
folder in one `GALAXIA_FIRST_PARTY_APPS` names, never here.

A wheel ships this folder inside the package (`application_layer/installer/apps/`, setup.py's build), where the
installer finds it once installed.
