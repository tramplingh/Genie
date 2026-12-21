# Twiggy Genie

Order food from any AI assistant, over MCP. Built for India AI Open 2026, Round 2, AI Engineer (Build).

Work in progress. This README covers only what exists today.

## Run it locally

You need [uv](https://docs.astral.sh/uv/). It installs Python 3.13 and the dependencies.

```bash
uv sync
```

```bash
uv run uvicorn app.main:app --reload
```

Then open <http://127.0.0.1:8000/api/health>. API docs are at <http://127.0.0.1:8000/docs>.

## Check it

```bash
uv run pytest
```

```bash
uv run ruff check . && uv run ruff format --check .
```
