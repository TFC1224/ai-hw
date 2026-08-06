"""Controller: glues syslog -> translator -> decision_engine -> dispatcher.

The controller runs a single-threaded main loop:
    1. Tail the syslog file for new lines.
    2. Translate each line into a 5-D state.
    3. POST /decide to the decision engine to obtain an action.
    4. Dispatch the action via a pluggable backend (CLI / dry-run).

It is intentionally a thin orchestrator. All interesting logic lives in the
three sibling packages: `translator`, `decision_engine`, `simulation_env`.
"""

__version__ = "0.1.0"