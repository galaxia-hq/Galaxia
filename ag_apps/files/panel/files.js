// The Files app's panel: galaxia_app.fileedit's (served by Galaxia, /_galaxia/fileedit/), its text files edited plain
// (plain.js's part, given to edAdd) -- no live document, no mode, no conflict zone, no actors' branches to approve. Its
// one entry (index.html): the rest imported.
import { edAdd } from "/_galaxia/fileedit/editor.js";
import { edPlain } from "/_galaxia/fileedit/plain.js";
import { edStart } from "/_galaxia/fileedit/start.js";

edAdd({ plain: edPlain });
edStart();
