"""Claude's calls (DESIGN.md, "Step 20c": its plugin's `calls` part): its context-management side -- its adaptor
(adaptor.py) and its hook (hook.py), by name, which its hook servers run."""

from ..base import CallsBase


class ClaudeCalls(CallsBase):
    """Claude's calls part."""

    adaptor = "galaxia.agents.execution.harnesses.claude.adaptor:ClaudeAdaptor"
    hook = "galaxia.agents.execution.harnesses.claude.hook:ClaudeHook"
