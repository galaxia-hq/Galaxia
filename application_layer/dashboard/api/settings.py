"""ag's settings, its config.toml, which the agent layer reads and writes (agent_layer/runtime/config.py): read, the
Gatherer's model set, a new gatherer's defaults or the file itself set -- each through AgentAPI (`config`, `set_model`,
`set_defaults`, `save_config`)."""

from fastapi import APIRouter
from starlette.responses import Response

from ..models import Settings
from .common import Agents, Body, Errors, answer

router = APIRouter(route_class=Errors)


@router.get("/api/settings", response_model=Settings)
def read(agents: Agents) -> Response:
    """ag's settings, its config.toml (settings.py)."""
    return answer(agents.config())


@router.post("/api/settings/model", response_model=Settings)
def model(agents: Agents, body: Body) -> Response:
    """{model, api_base?, key_env?}: the Gatherer's model, by `ag model` -> the settings."""
    opt = lambda k: None if body.get(k) is None else str(body[k])    # noqa: E731
    model_set = agents.set_model(str(body.get("model") or ""), api_base=opt("api_base"), key_env=opt("key_env"))
    return answer({**agents.config(), "said": model_set.said})


@router.post("/api/settings/defaults", response_model=Settings)
def defaults(agents: Agents, body: Body) -> Response:
    """{version, policy?, pollers?, gatherer?}: a new gatherer's defaults -> the settings."""
    pollers = body.get("pollers")
    return answer(agents.set_defaults(
        str(body.get("version") or ""), policy=None if body.get("policy") is None else str(body["policy"]),
        pollers=None if pollers is None else [str(p) for p in pollers] if isinstance(pollers, list) else [],
        gatherer=None if body.get("gatherer") is None else str(body["gatherer"])))


@router.post("/api/settings/file", response_model=Settings)
def config_file(agents: Agents, body: Body) -> Response:
    """{version, text}: config.toml as the reader edited it -> the settings."""
    return answer(agents.save_config(str(body.get("text") or ""), str(body.get("version") or "")))
