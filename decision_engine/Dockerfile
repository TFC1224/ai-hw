# Decision Engine — Docker image
#
# Build:   docker build -t decision_engine decision_engine/
# Run:     docker run --rm -p 8000:8000 decision_engine
# Test:    curl -s http://localhost:8000/health
#
# Environment overrides (set with -e):
#   DECISION_ALGORITHM=alpha_beta | minimax | mcts
#   DECISION_DEPTH=3
#   DECISION_TIMEOUT_SEC=1.0
#   DECISION_DETECTION_PROB=0.23
#   PORT=8000

FROM python:3.11-slim

# Disable bytecode writing and force unbuffered stdout for cleaner logs.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Copy the slim dependency list first to maximize layer caching.
COPY experiments/requirements.txt /app/experiments/requirements.txt
COPY requirements-system.txt /app/requirements-system.txt

# Install ONLY the system-extension deps — fastapi / uvicorn / pydantic.
# The decision engine itself does not need torch, transformers, or pandas.
# (torch is excluded here because the Docker image is meant to be lightweight.)
RUN pip install --no-cache-dir \
        -r /app/requirements-system.txt

# Copy the engine package plus the experiments source tree (read-only at
# runtime, but we need it on disk so `from experiments...` works).
COPY decision_engine/ /app/decision_engine/
COPY experiments/ /app/experiments/

# Make sure the repo root is the working directory so relative imports
# inside `experiments/` (e.g. calibration.json paths) resolve correctly.
WORKDIR /app

EXPOSE 8000

# Healthcheck uses the /health endpoint.
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD python -c "import httpx, sys; \
        sys.exit(0 if httpx.get('http://localhost:8000/health', timeout=3).status_code == 200 else 1)"

CMD ["uvicorn", "decision_engine.app:app", \
     "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]