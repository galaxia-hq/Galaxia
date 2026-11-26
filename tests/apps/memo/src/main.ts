// Memo's program: what its manifest's command runs, built (build.mjs) into dist/backend.mjs. Connected over its stdin
// and stdout, its handlers registered, served until the dashboard closes the connection.
import { connect } from "@galaxia/app";
import { setup } from "./backend.ts";

const galaxia = await connect(); // the hello; every later connect() gives the same object
setup(galaxia);
await galaxia.run(); // served until the dashboard closes the connection; what follows is the program's cleanup
