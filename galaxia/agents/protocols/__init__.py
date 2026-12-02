"""Every contract between the agent layer's parts (DESIGN.md, "Step 22": `protocols/`), and nothing that answers one:
the wire ones as interfaces in the request protocol's format (galaxia/utils/rpc/interface.py), each with its clients
generated beside it (`python -m galaxia.utils.rpc.generate <interface>.json`; tests/test_rpc.py checks them up to date).

    context.json         the context service's (galaxia/agents/context/service.py): what each model call sees --
                         context_client.py (Python: typed calls, threads and asyncio) and context_client.ts (Node, Bun)
"""
