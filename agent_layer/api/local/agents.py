"""Agents: start, send, stop, answer, close, reopen, discard, rename; agents, state, detail, harnesses, models
(DESIGN.md, "AgentAPI"), done with today's code until stage 3 moves it into the agent layer."""

from .parts import AgentParts


class AgentsCalls:
    parts: AgentParts
