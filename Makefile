# ai-MCTS system pipeline — Makefile
#
# Targets:
#   make install   — install only the system-extension Python deps
#   make test      — run pytest on the new modules
#   make engine    — start the Decision Engine on :8000
#   make controller— start the controller (assumes engine is running)
#   make sim       — generate synthetic syslog lines for a demo
#   make demo      — full end-to-end smoke test in one shot
#   make stop      — kill any locally running engine / controller
#   make clean     — remove generated artifacts
#
# All targets are .PHONY so re-invocation always re-runs.

PY      := python
PIP     := $(PY) -m pip
PORT    := 8000
ENGINE_LOG := .engine.log
CTRL_LOG   := .controller.log
SYSLOG_PATH := simulation_env/syslog_stream.log

.PHONY: install test engine controller sim demo stop clean help

help:
	@echo "Targets:"
	@echo "  install     pip install -r requirements-system.txt"
	@echo "  test        pytest all new modules + system_smoke_tests"
	@echo "  engine      uvicorn decision_engine.app:app (port=$(PORT))"
	@echo "  controller  python -m controller.main_loop"
	@echo "  sim         python -m simulation_env.syslog_generator --append --interval 1.5"
	@echo "  demo        in-process end-to-end smoke test (no Packet Tracer needed)"
	@echo "  stop        kill local engine/controller processes"
	@echo "  clean       remove generated logs"

install:
	$(PIP) install -r requirements-system.txt

test:
	$(PY) -m pytest -q \
		decision_engine/tests \
		controller/tests \
		translator/tests \
		simulation_env/tests \
		system_smoke_tests

engine:
	$(PY) -m uvicorn decision_engine.app:app --host 0.0.0.0 --port $(PORT) --workers 1

controller:
	$(PY) -m controller.main_loop \
		--syslog $(SYSLOG_PATH) \
		--dispatch-backend dry_run \
		--translator-backend regex

sim:
	$(PY) -m simulation_env.syslog_generator \
		--output $(SYSLOG_PATH) \
		--interval 1.0 \
		--max-events 10 \
		--append

demo:
	@echo "[demo] writing sample syslog to $(SYSLOG_PATH)..."
	@$(PY) -m simulation_env.syslog_generator \
		--output $(SYSLOG_PATH) \
		--interval 1.5 \
		--max-events 5
	@echo "[demo] running controller (--once) against an in-process engine..."
	@$(PY) -m scripts.smoke_e2e

stop:
	-@if [ -f .engine.pid ]; then kill `cat .engine.pid` 2>/dev/null; rm -f .engine.pid; fi
	-@if [ -f .controller.pid ]; then kill `cat .controller.pid` 2>/dev/null; rm -f .controller.pid; fi

clean:
	rm -f $(ENGINE_LOG) $(CTRL_LOG) .engine.pid .controller.pid
	rm -f $(SYSLOG_PATH)