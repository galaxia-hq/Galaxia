"""The agent layer's kit for the home: a kit of its own, like harness_kit (DESIGN.md, "Plan"). The application layer no
longer uses it (step 13a): it keeps its own data at the top of Galaxia's home
(application_layer/server/galaxia_home.py), and asks the agent layer where the home is (agent_layer.api.where).

    home     where Galaxia's home is (GALAXIA_HOME, default ~/.galaxia) and ag's in it (<galaxia home>/ag), and how ag
             lays its own out
    own      the agent layer's own folder of Galaxia's home, <galaxia home>/agent_layer/
    store    the agent layer's own database there, agent.db: each table declared by the module that keeps it (OWNERS,
             loaded by their names)
    ptys     a process in a pseudo-terminal of its own, and what it printed: an agent's terminal's

It imports neither layer (agent_layer, application_layer); tests/test_layers.py checks it.
"""
