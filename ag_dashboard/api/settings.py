"""ag's settings, its config.toml (settings.py): read, and the Gatherer's model set, through AgentAPI
(agent_layer/api/local/settings.py, DESIGN.md's stage 2); a new gatherer's defaults, or the file itself, set."""

from fastapi import APIRouter
from starlette.responses import Response

from .. import settings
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
def defaults(body: Body) -> Response:
    """{version, policy?, pollers?, gatherer?}: a new gatherer's defaults -> the settings."""
    pollers = body.get("pollers")
    return answer(settings.set_defaults(
        str(body.get("version") or ""), None if body.get("policy") is None else str(body["policy"]),
        None if pollers is None else [str(p) for p in pollers] if isinstance(pollers, list) else [],
        None if body.get("gatherer") is None else str(body["gatherer"])))


@router.post("/api/settings/file", response_model=Settings)
def config_file(body: Body) -> Response:
    """{version, text}: config.toml as the reader edited it -> the settings."""
    return answer(settings.save_text(str(body.get("text") or ""), str(body.get("version") or "")))
