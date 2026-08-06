"""Decision Engine: FastAPI micro-service that wraps the game-theoretic
search algorithms (alpha-beta, Minimax, MCTS) into an HTTP API.

The service accepts a 5-dimensional state vector and returns the optimal
defender action computed via alpha-beta pruning (default) or another
configured search method.

The underlying implementation is **reused** from `experiments/` via
``sys.path`` injection so there is a single source of truth.
"""

__version__ = "0.1.0"