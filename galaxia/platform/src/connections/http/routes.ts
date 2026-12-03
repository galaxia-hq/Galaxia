// The routes of the platform's own origin the Python server answers (application_layer/server/api/*.py: those kept,
// DESIGN.md, step 15, section 5) and the part that answers each: a route no part has registered yet is answered 501
// {"error": "<route>: not here yet (the TypeScript platform's <part>/, step 15.N)"} -- the TypeScript platform built
// part by part, each phase registering its part's routes before these (the router takes the first that matches).
import { failure, jsonBody } from "../../shared/http_answers.ts";
import { notHereYet } from "../../shared/phases.ts";
import type { Router } from "./router.ts";

/** [method, path, owner] of each route the Python server answers that is a part's. */
export const ROUTES: readonly (readonly [string, string, string])[] = [
  ["GET", "/api/home", "overview"],
  ["GET", "/api/stream", "overview"],
  ["GET", "/api/apps", "apps"],
  ["POST", "/api/apps/open", "relationships"],
  ["POST", "/api/apps/close", "relationships"],
  ["POST", "/api/apps/rename", "relationships"],
  ["POST", "/api/apps/attach", "relationships"],
  ["POST", "/api/apps/detach", "relationships"],
  ["GET", "/api/apps/events", "apps"],
  ["POST", "/api/apps/notify", "apps"],
  ["POST", "/api/apps/notices/settle", "apps"],
  ["POST", "/api/apps/call", "apps"],
  ["POST", "/api/apps/settings", "apps"],
  ["POST", "/api/apps/guard", "live_docs"],
  ["POST", "/api/apps/agent", "tool_gateway"],
  ["POST", "/api/apps/agent/call", "tool_gateway"],
  ["GET", "/api/apps/requests", "installer"],
  ["GET", "/api/apps/requests/{rid}", "installer"],
  ["POST", "/mcp/{actor}", "tool_gateway"],
  ["GET", "/api/apps/catalog", "installer"],
  ["POST", "/api/apps/stage", "installer"],
  ["POST", "/api/apps/install", "installer"],
  ["POST", "/api/apps/discard", "installer"],
  ["POST", "/api/apps/uninstall", "installer"],
  ["GET", "/api/files/changes", "live_docs"],
  ["POST", "/api/tasks", "relationships"],
  ["POST", "/api/folders", "relationships"],
  ["POST", "/api/gatherer-folders", "relationships"],
  ["POST", "/api/actors/{op:path}", "relationships"],
  ["POST", "/api/groups/manage", "relationships"],
  ["POST", "/api/saved", "relationships"],
  ["POST", "/api/seen", "relationships"],
  ["POST", "/api/discard", "agents"],
  ["POST", "/api/sessions", "agents"],
];
/** The harness's control routes (--test-control alone): apps/'s (src/testing/, step 15.5). */
export const TEST_ROUTES: readonly (readonly [string, string, string])[] = [
  ["POST", "/_test/call", "apps"],
  ["POST", "/_test/flush", "apps"],
  ["POST", "/_test/backend", "apps"],
  ["POST", "/_test/adopt", "apps"],
  ["GET", "/_test/schedules", "apps"],
  ["POST", "/_test/schedules", "apps"],
  ["POST", "/_test/schedules/tick", "apps"],
];

/** Each route of ROUTES (and, a test's, TEST_ROUTES) answered "not here yet", after the parts' own -- a POST's body
 * read first, as every one the Python server answers takes a JSON object (api/common.py's Body: else 400), but an
 * agent's MCP endpoint's, read as JSON-RPC. */
export function notHereYetRoutes(router: Router, testControl: boolean): void {
  for (const [method, path, owner] of [...ROUTES, ...(testControl ? TEST_ROUTES : [])])
    router.add(
      method,
      path,
      (req) => {
        if (method === "POST" && !path.startsWith("/mcp/")) jsonBody(req.body);
        return failure(501, notHereYet(`${method} ${path}`, owner));
      },
      "http",
    );
}
