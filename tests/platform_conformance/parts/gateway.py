"""gateway/: agents' way to the apps' tools -- /mcp/<actor> (the apps' tools and the platform's own, their
instructions, each call to the instance it names), `galaxia apps` for an agent (/api/apps/agent, /agent/call),
agapps, what an agent is given at launch, an agent's asking to install (application_layer/server/tool_gateway.py,
mcp.py, app_requests.py, contributions.py's launch).

Rules held: MCP's initialize answered with the protocol version asked (Claude Code's and codex's), its server's
name and instructions; ping; tools/list the actor's group's apps' tools and the platform's five; tools/call of a tool
of an instance the actor may use, and of one it may not (an error result, not a protocol error); a method no one
answers -32601; a notification answered nothing; a body not JSON refused; `galaxia apps` listing an actor's apps and
calling one; the requests waiting for the user."""

CLAUDE = {"protocolVersion": "2025-06-18", "capabilities": {"roots": {}},
          "clientInfo": {"name": "claude-code", "version": "2.1.314"}}
CODEX = {"protocolVersion": "2025-03-26", "capabilities": {"elicitation": {}},
         "clientInfo": {"name": "codex-mcp-client", "title": "Codex", "version": "0.164.0"}}


def _actor(s, harness: str = "codex") -> str:
    """An actor the platform runs (MCP serves those alone): one made now, as the page makes one."""
    got = s.system().value("agents.create", {"group": "g", "cwd": s.work, "harness": harness})
    return got["session_id"]


def _tools(got) -> list:
    return sorted(t.get("name") for t in (((got or {}).get("result") or {}).get("tools") or []))


def scenario_initialize_as_each_harness_asks(s):
    """initialize as Claude Code and as codex send it; the initialized notification; ping; an actor not run here."""
    c1, c2 = _actor(s), _actor(s, "claude")
    s.mcp("c1", {"jsonrpc": "2.0", "id": 0, "method": "ping"}, label="an actor not run here")
    s.mcp(c2, {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": CLAUDE}, label="initialize, Claude Code")
    s.mcp(c1, {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": CODEX},
          {"mcp-protocol-version": "2025-03-26"}, label="initialize, codex")
    s.mcp(c1, {"jsonrpc": "2.0", "method": "notifications/initialized"}, label="initialized")
    s.mcp(c1, {"jsonrpc": "2.0", "id": 1, "method": "ping"})


def scenario_tools_listed_and_called(s):
    """tools/list for an actor (before and after Notepad is in its task); tools/call of Notepad's `add` -- by it, by
    another -- and platform_ls."""
    c1, c2 = _actor(s), _actor(s)
    got = s.mcp(c1, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, label="tools/list, nothing open")
    s.saw("their names", _tools(got))
    inst = s.d.open("notepad", "g", s.work)
    s.d.in_task(inst, c1)
    got = s.mcp(c1, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, label="tools/list, Notepad in its task")
    names = _tools(got)
    s.saw("their names, now", names)
    add = next((n for n in names if n.endswith("add")), "notepad_add")
    s.mcp(c1, {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": add, "arguments": {"text": "x"}}},
          label="tools/call add")
    s.mcp(c2, {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": add, "arguments": {"text": "x"}}},
          label="tools/call add, not its")
    s.mcp(c1, {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "platform_ls",
                                                                                "arguments": {"path": "g"}}})


def scenario_what_it_refuses(s):
    """A method no one answers; a tool not there; a body not JSON; GET."""
    c1 = _actor(s)
    s.mcp(c1, {"jsonrpc": "2.0", "id": 1, "method": "resources/list"}, label="a method no one answers")
    s.mcp(c1, {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "nope", "arguments": {}}},
          label="a tool not there")
    s.http("POST", f"/mcp/{c1}", b"{nope", label="not JSON")
    s.http("POST", f"/mcp/{c1}", [{"jsonrpc": "2.0", "id": 9, "method": "ping"}], label="a batch")
    s.http("GET", f"/mcp/{c1}", label="GET")


def scenario_galaxia_apps_for_an_agent(s):
    """/api/apps/agent (`galaxia apps` of an actor), /api/apps/agent/call (a tool), /api/apps/requests."""
    c1 = _actor(s)
    inst = s.d.open("notepad", "g", s.work)
    s.d.in_task(inst, c1)
    s.http("POST", "/api/apps/agent", {"actor": c1})
    s.http("POST", "/api/apps/agent/call", {"actor": c1, "tool": "notepad_add", "args": {"text": "y"}})
    s.http("POST", "/api/apps/agent", {"actor": "nobody"}, label="no such actor")
    s.http("GET", "/api/apps/requests")
    s.http("GET", "/api/apps/requests/nope", label="no such request")
