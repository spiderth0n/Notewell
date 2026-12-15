PY ?= python3
VENV = .venv
BIN = $(VENV)/bin

.PHONY: help install test lint run demo clean

help:
	@echo "make install  - create .venv and install notewell with dev extras"
	@echo "make test     - run pytest"
	@echo "make lint     - run ruff"
	@echo "make run      - build the sample notes and serve them at http://127.0.0.1:8080"
	@echo "make demo     - build the site, search, and handshake with the MCP server"

$(BIN)/notewell:
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -q -e ".[dev]"

install: $(BIN)/notewell

test: install
	$(BIN)/pytest -q

lint: install
	$(BIN)/ruff check .

run: install
	$(BIN)/notewell serve --out dist/site

demo: install
	$(BIN)/notewell build --out dist/site
	$(BIN)/notewell search "offline pwa"
	$(BIN)/notewell backlinks "Wikilinks"
	@printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05"}}' \
	  '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
	  '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"search_notes","arguments":{"query":"graph"}}}' \
	  | $(BIN)/notewell mcp | head -c 1500; echo

clean:
	rm -rf dist _site .pytest_cache .ruff_cache
