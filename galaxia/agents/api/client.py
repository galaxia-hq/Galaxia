"""The application's name for galaxia.agents.protocols.agent_client (DESIGN.md, "As built (22.4a)"): the platform's
client of the agent service. Nothing of its own: the application layer imports galaxia's agents through
galaxia.agents.api alone."""

from galaxia.agents.protocols.agent_client import (ENV, SOCKET, IN_PROCESS, LOOPBACK, SUPERVISED, MODES, WAIT,
                                                   STOPS_WITH_PLATFORM, READS, Lost, Mismatch, SocketAgentAPI, chosen,
                                                   mode, refusal, agent_error, start_daemon, handlers_for)

__all__ = ["ENV", "SOCKET", "IN_PROCESS", "LOOPBACK", "SUPERVISED", "MODES", "WAIT", "STOPS_WITH_PLATFORM", "READS",
           "Lost", "Mismatch", "SocketAgentAPI", "chosen", "mode", "refusal", "agent_error", "start_daemon",
           "handlers_for"]
