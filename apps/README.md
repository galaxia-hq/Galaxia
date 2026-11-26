# Galaxia's first party apps

The apps Galaxia ships with itself (DESIGN.md, "The end: Galaxia as a platform, a compositor and apps"): Chat, the
Sidebar, Monitor, Groups, the Launcher, Notifications and Settings, as each moves out of the page. Here now: Chat
(`chat/`: every agent's pane -- its panel in `chat/panel/`, a package of the front end's workspace built into
`chat/panel/dist/`).

Each is a folder of its own, `apps/<name>/`, as any app is: its manifest (`app.toml`), its panel, and -- Chat -- its
backend. What sets them apart is where they are, nothing in them: an app read from its folder here is *first party*
(the installer's `finding.SHIPPED` and `first_party`, which galaxia_interface's `capabilities.first_party` decides), the only
kind that may ask a capability of the system tier (`chat`, `home`, `organize`, `layout`, `config`, `manage_apps`,
`notifications`) -- versioned with Galaxia itself, so built and tested in
this repository. Every home has them, and none can be uninstalled.

An app any home may install or not belongs in a repository of its own (github.com/szeighami/galaxia-<app>), listed by
Galaxia's index (`application_layer/installer/index.toml`), never here. A test that needs a first party app puts its
folder in one `GALAXIA_FIRST_PARTY_APPS` names, never here.

A wheel ships this folder inside the package (`application_layer/installer/apps/`, setup.py's build), where the
installer finds it once installed.
