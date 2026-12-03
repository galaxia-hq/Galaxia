"""The platform's FastAPI app (`create`): its routers (api/, one per feature), each request first through `OwnPage`
-- the query read as the page's (`first_values`), and only the platform's own page let write -- and errors answered
as the page reads them (api/common.py). `uvicorn` is the server that runs it (server.py's `serve_forever`).

`python -m application_layer.server --routes` prints `routes()`: every route, with what its handler's docstring says first;
`--openapi`, `schema()`: the routes' OpenAPI schema, which the page's types are generated from."""

import asyncio
import importlib.util
from typing import List, Optional, Tuple
from urllib.parse import parse_qsl, urlencode, urlsplit

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException

from . import models, server
from .api import common, files, home, page, sessions, stream
from .api import app_catalog, page_socket
from .api import apps as apps_api

ROUTERS = (page.router, home.router, stream.router, files.router, sessions.router,
           page_socket.router,                        # the page's own connection: the compositor's `galaxia`
           apps_api.router,                           # the apps' host (app_host.py)
           app_catalog.router)                        # `galaxia apps`: installed, installing, uninstalling
WEBSOCKETS = "wsproto" if importlib.util.find_spec("wsproto") else "none"   # without it, no page's or panel's socket
WRITES = ("POST", "PUT", "PATCH", "DELETE")


def create(srv: Optional["server.Server"] = None) -> FastAPI:
    """The app over `srv`'s parts (its sessions, shared files, apps, ...: what the routes share); without one, only to
    list its routes or make its schema."""
    app = FastAPI(title="Galaxia", docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
    app.state.server = srv
    app.state.streams = set()                    # the open streams' cancel scopes (common.Events), ended on a stop
    for router in ROUTERS:
        app.include_router(router)
    if srv is not None and getattr(srv, "test_control", False):   # a test's server alone: never listed (`routes`,
        from .api import test_control                              # `schema`), never on another's
        app.include_router(test_control.router)
    app.add_middleware(OwnPage)
    app.add_middleware(apps_api.Origins)         # outermost: an app's origin never reaches the platform's routes
    app.add_exception_handler(HTTPException, _no_route)
    app.add_exception_handler(RequestValidationError, _not_valid)
    app.add_exception_handler(common.Answered, _answered)
    return app


def routes() -> List[Tuple[str, str, str]]:
    """(methods, path, what it answers) of every route, in the routers' order: what it answers, the first paragraph of
    its handler's docstring, on one line."""
    out = []
    for router in ROUTERS:
        for route in router.routes:
            doc = " ".join((route.endpoint.__doc__ or "").strip().split("\n\n")[0].split())
            out.append((", ".join(sorted(getattr(route, "methods", None) or ["WEBSOCKET"])), route.path, doc))
    return out


#: Answers the page's and panels' types are made of that no route names any longer: the system tier's agents.* calls
#: answer them (their routes dropped in step 15.0: DESIGN.md, "Step 15", choice 6), described in the schema as before.
ANSWERED_BY_CALLS = (models.Agent, models.Context, models.History, models.Transcript, models.Event, models.ChatView,
                     models.Files)


def schema() -> dict:
    """The routes' OpenAPI schema (FastAPI's, from each route's parameters and `response_model`: models.py), which the
    page's types are generated from (frontend/compositor/scripts/gen-types.mjs) -- less the 422 answer FastAPI describes for a
    request it finds invalid: this app answers it 404 "not found" (`_not_valid`) -- with the answers no route names
    (ANSWERED_BY_CALLS) described among its components, as FastAPI describes a route's."""
    got = create().openapi()
    described_alone = FastAPI()
    for n, model in enumerate(ANSWERED_BY_CALLS):
        described_alone.add_api_route(f"/{n}", _nothing, methods=["GET"], response_model=model)
    have = got.setdefault("components", {}).setdefault("schemas", {})
    for name, described in described_alone.openapi().get("components", {}).get("schemas", {}).items():
        have.setdefault(name, described)
    got["components"]["schemas"] = dict(sorted(have.items()))
    for route in got["paths"].values():
        for operation in route.values():
            operation.get("responses", {}).pop("422", None)
    for name in ("HTTPValidationError", "ValidationError"):
        got.get("components", {}).get("schemas", {}).pop(name, None)
    for described in got.get("components", {}).get("schemas", {}).values():   # (AgentAPI's records, TypedDicts, as
        models._described(described, None)                                    # models.py's own are described)
    return got


def _nothing() -> None:
    """(A route of schema()'s own app, never served: it describes an answer.)"""


def uvicorn_server(app: FastAPI) -> "Uvicorn":
    """uvicorn's server for the app (h11, quiet; WebSockets by wsproto, uncompressed: this machine's), its open streams
    ended as it stops."""
    config = uvicorn.Config(app, http="h11", ws=WEBSOCKETS, ws_per_message_deflate=False, lifespan="off",
                            log_config=None, log_level="warning",
                            access_log=False, proxy_headers=False, server_header=False,
                            timeout_keep_alive=server.IDLE_SECONDS, timeout_graceful_shutdown=server.STOP_SECONDS,
                            h11_max_incomplete_event_size=server.MAX_HEAD)
    return Uvicorn(config, lambda: common.end_streams(app))


class Uvicorn(uvicorn.Server):
    """uvicorn's server, its open streams ended as it stops, once it takes no new connection (a page's stream would
    open again): each stream's response ends, so its connection closes, as uvicorn waits for every one to."""

    def __init__(self, config: uvicorn.Config, end_streams):
        super().__init__(config)
        self.end_streams = end_streams

    async def shutdown(self, sockets=None):
        for listening in getattr(self, "servers", []):
            listening.close()
        self.end_streams()
        await super().shutdown(sockets)

    async def add_socket(self, sock) -> None:
        """One more listening socket served, as those it started with are (an app's panel's port, app_ports.py: an app
        found after it started) -- once it has started; none once it is stopping."""
        while not self.started and not self.should_exit:
            await asyncio.sleep(0.05)
        if self.should_exit:
            return
        config = self.config

        def protocol():
            return config.http_protocol_class(config=config, server_state=self.server_state,
                                              app_state=self.lifespan.state)
        self.servers.append(await asyncio.get_running_loop().create_server(protocol, sock=sock,
                                                                           backlog=config.backlog))


def first_values(query: bytes) -> bytes:
    """The query as the page's routes read it, as http.server's handler did (parse_qs, the first of each): a value
    left blank is no value, and a key given twice is its first."""
    out = {}
    for k, v in parse_qsl(query.decode("latin-1")):
        out.setdefault(k, v)
    return urlencode(out).encode("ascii")


def own_page(headers: Headers, host_named: bool, json_only: bool = True) -> bool:
    """Whether a write comes from the platform's own page: JSON (which a page elsewhere can send only after a
    preflight this server never answers), from no other origin, to this host as named (not a name rebound to it)."""
    origin = headers.get("origin")
    return (not json_only or (headers.get("content-type") or "").split(";")[0].strip() == "application/json") \
        and (origin is None or urlsplit(origin).netloc == (headers.get("host") or "")) and host_named


class OwnPage:
    """Every request's query read as the page's (`first_values`), its path's leading slashes made one, as http.server's
    handler did; a read (GET) answered only to this host as named (`named_here`), else 403, so a page elsewhere whose
    name was rebound to this address reads nothing; and a write (POST, PUT, PATCH, DELETE) taken from the platform's own page only (`own_page`), its body
    no larger than MAX_BODY: else 403 -- or, a body too large from the page to /api, 400 -- its connection not used
    again. PUT, PATCH and DELETE never (an app's panel, on its own origin, is api/apps.py's `Origins`'). A method other
    than these and GET: 501, as http.server's handler answered it -- so no preflight is ever answered."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        scope = dict(scope, query_string=first_values(scope.get("query_string") or b""))
        if scope["path"].startswith("//"):          # one slash, as http.server made of a path's leading slashes
            scope["path"] = "/" + scope["path"].lstrip("/")
            if scope.get("raw_path"):
                scope["raw_path"] = b"/" + scope["raw_path"].lstrip(b"/")
        method, path = scope["method"], scope["path"]
        headers = Headers(scope=scope)
        host_named = common.named_here(headers.get("host"), scope["app"].state.server if "app" in scope else None)
        if method == "GET":                          # read only by this host as named: a page elsewhere whose name was
            if not host_named:                       # rebound to this address reads nothing (its settings, its agents)
                return await common.failure(403, common.REFUSED)(scope, receive, send)
            return await self.app(scope, receive, send)
        if method not in WRITES:
            return await common.send(501, f"Unsupported method ({method!r})".encode(), "text/plain")(scope, receive, send)
        limit = server.MAX_BODY
        try:
            length = int(headers.get("content-length") or 0)
        except ValueError:
            length = -1
        large = not 0 <= length <= limit
        refused = common.failure(403, common.REFUSED)
        ok = method == "POST" and own_page(headers, host_named)
        if large:                                    # its body left unread: the connection is not used again
            answer = refused if not ok else common.failure(400, "a JSON object, please")
            answer.headers["connection"] = "close"
            return await answer(scope, receive, send)
        if not ok:
            return await refused(scope, receive, send)
        return await self.app(scope, receive, send)


async def _no_route(request: Request, exc: HTTPException):
    """No route for the path, or not for its method: "not found", as http.server's handler said it."""
    if exc.status_code in (404, 405):
        return common.not_found()
    return common.send(exc.status_code, str(exc.detail).encode(), "text/plain")


async def _not_valid(request: Request, exc: RequestValidationError):
    """A query or path not as the route takes it (a number that is not one, a name left out): not found, as http.server's
    handler found no route for it."""
    return common.not_found()


async def _answered(request: Request, exc: common.Answered):
    return exc.response
