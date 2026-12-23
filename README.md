# Twiggy Genie

Order food from any AI assistant, over MCP. Built for India AI Open 2026, Round 2, AI Engineer (Build).

Work in progress. This README covers only what exists today.

## Run it locally

You need [uv](https://docs.astral.sh/uv/), which installs Python 3.13 and the dependencies, and Docker for Postgres.

```bash
uv sync
```

```bash
cp .env.example .env
```

```bash
docker compose up -d --wait
```

```bash
uv run --env-file .env python -m app.migrate
```

```bash
uv run --env-file .env uvicorn app.main:app --reload
```

Then open <http://127.0.0.1:8000/api/health>. API docs are at <http://127.0.0.1:8000/docs>.

## Get a test token

`POST /api/eval/token` creates a fresh user with the profile you send and returns their bearer token. It needs no login.

```bash
curl -s -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

The reply is `{"token": "..."}`. Send it as a header, for example to see the profile behind it:

```bash
curl -s http://127.0.0.1:8000/api/me -H "Authorization: Bearer YOUR_TOKEN"
```

| Field | Values |
|---|---|
| `diet` | `veg`, `jain`, `eggetarian`, `nonveg` |
| `allergens` | Any of `dairy`, `gluten`, `soy`, `peanut`, `tree_nut`, `egg`, `shellfish`. Optional. |
| `city` | `Bengaluru`, `Mumbai`, `Delhi`, `Hyderabad`, `Chennai`, `Pune` |
| `budget` | Rupees. Optional. |

An unknown value returns 422 instead of being ignored. Test users live at the centre of their city, and their tokens last 7 days.

## Connect an MCP client

The MCP server is at `/mcp` (Streamable HTTP). Send the token as `Authorization: Bearer YOUR_TOKEN`. With [MCP Inspector](https://github.com/modelcontextprotocol/inspector):

```bash
npx @modelcontextprotocol/inspector --cli http://127.0.0.1:8000/mcp --transport http \
  --header "Authorization: Bearer YOUR_TOKEN" --method tools/list
```

| Tool | Status |
|---|---|
| `view_cart` | Works |
| `search_restaurants`, `get_menu`, `add_to_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order` | Schemas are published. Calls return `NOT_BUILT`. |

## Check it

The tests need the local Postgres. They create their own database and drop it afterwards.

```bash
uv run pytest
```

```bash
uv run ruff check . && uv run ruff format --check .
```

## Data

`data/` holds the organizers' restaurants and dishes, unmodified. `app/catalogue.py` loads them into memory once.
Restaurant descriptions are untrusted, so the app rebuilds each one from the cuisine and city and drops the original text.

## Database

`migrations/` holds the schema as plain SQL. `python -m app.migrate` runs any new file once, then copies the catalogue into the database. It is safe to run on every deployment.

The database itself refuses a cart with dishes from two restaurants, and any order without its own user's unused confirmation.
