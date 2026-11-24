"""galaxia_app: what a Galaxia app is written with (DESIGN.md, "Apps"). An app runs in its own process and talks to
Galaxia only through this library, over its stdin and stdout; its panel through the panel kit. Both carry the calls
`definition.py` defines once.

    definition      the `galaxia` object's calls and an app's handlers, with what each takes and answers

Standard library only: an app installs this package and nothing of the dashboard."""
