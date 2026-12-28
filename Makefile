PY := .venv/bin/python
PROJECT_PYTHON := $(shell cat .python-version)
UV := UV_PYTHON="$(PROJECT_PYTHON)" UV_PROJECT_ENVIRONMENT="$(CURDIR)/.venv" uv
EXPORT := $(UV) export --project personainsight-api --locked --no-emit-project --no-annotate --no-header
.PHONY: init init-db install build up dev dev-restart down restart status logs test integration migrate backup example demo check-lock lock tools-docs
init:
	@test -e .env || (umask 077 && cp .env.example .env)
install: init
	$(UV) sync --project personainsight-api --locked --extra demo
	cd personainsight-console && pnpm install --frozen-lockfile
lock:
	$(UV) lock --project personainsight-api
	$(EXPORT) --output-file personainsight-api/requirements.lock >/dev/null
check-lock:
	$(EXPORT) | diff -u personainsight-api/requirements.lock -
build:
	./compose.sh build
up:
	./compose.sh up -d --wait
dev:
	./compose.sh --dev up -d --wait
dev-restart:
	./compose.sh --dev up -d --force-recreate --wait backend
down:
	./compose.sh down
restart:
	./compose.sh up -d --force-recreate --wait
status:
	./compose.sh ps
logs:
	./compose.sh logs --tail 100 -f
test:
	$(PY) -m unittest discover -s personainsight-api/tests
	node --test personainsight-console/tests/*.test.mjs
	$(PY) -m unittest discover
	cd example && ./run_demo.sh list >/dev/null
	./scripts/run_example.sh preview >/dev/null
integration:
	$(PY) -m unittest discover -s personainsight-api/tests
	./scripts/database/run_opengauss.sh
	TEST_PROFILE_DB=1 $(PY) -m unittest discover
init-db:
	./compose.sh run --rm --no-deps backend python -c 'from personainsight.repositories.database import initialize; initialize(fresh_only=True)'
migrate:
	./compose.sh run --rm --no-deps backend python -c 'from personainsight.repositories.database import initialize; initialize()'
backup:
	./scripts/database/run_opengauss.sh backup
example demo:
	./scripts/run_example.sh $(or $(ARGS),list)
tools-docs:
	$(PY) -m personainsight.cli.tool_docs
