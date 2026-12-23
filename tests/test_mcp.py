"""The MCP server over real HTTP, using the official client."""

import anyio
import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import create_mcp_http_client, streamable_http_client

from app.db import connect

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("client")]

TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    },
}


def get_token(server):
    profile = {"diet": "veg", "allergens": [], "city": "Bengaluru"}
    return httpx2.post(f"{server}/api/eval/token", json=profile).json()["token"]


async def call(server, token, action, mode="auto"):
    """Connect as this user and return the result of `await action(client)`."""
    headers = {"Authorization": f"Bearer {token}"}
    async with create_mcp_http_client(headers=headers) as http:
        transport = streamable_http_client(f"{server}/mcp", http_client=http)
        async with Client(transport, mode=mode) as client:
            return await action(client)


def fill_cart(database_url, token, server, quantity):
    me = httpx2.get(f"{server}/api/me", headers={"Authorization": f"Bearer {token}"}).json()
    with connect(database_url) as conn:
        conn.execute("insert into carts values (%s, 'R001')", (me["id"],))
        conn.execute(
            "insert into cart_items values (%s, 'R001', 'D0001', %s)", (me["id"], quantity)
        )


@pytest.mark.parametrize("mode", ["legacy", "2026-07-28"])
async def test_old_and_new_clients_see_all_tools_with_schemas(server, mode):
    result = await call(server, get_token(server), lambda c: c.list_tools(), mode)

    assert {tool.name for tool in result.tools} == TOOLS
    for tool in result.tools:
        assert tool.description
        assert tool.input_schema["type"] == "object"
        assert tool.output_schema["type"] == "object"


async def test_place_order_schema_requires_a_confirmation_id(server):
    result = await call(server, get_token(server), lambda c: c.list_tools())

    schema = next(tool for tool in result.tools if tool.name == "place_order").input_schema
    assert schema["required"] == ["confirmation_id"]


async def test_no_tool_lets_the_client_choose_user_address_or_price(server):
    result = await call(server, get_token(server), lambda c: c.list_tools())

    inputs = {name for tool in result.tools for name in tool.input_schema["properties"]}
    assert inputs == {
        "query",
        "cuisine",
        "veg_only",
        "max_price",
        "min_rating",
        "max_eta_minutes",
        "min_spice",
        "max_spice",
        "exclude_allergens",
        "restaurant_id",
        "dish_id",
        "quantity",
        "max_total",
        "confirmation_id",
        "order_id",
    }


@pytest.mark.parametrize("path", ["/mcp", "/mcp/"])
@pytest.mark.parametrize("authorization", [None, "Bearer nope", "Basic abc"])
async def test_requests_without_a_valid_token_get_401(server, path, authorization):
    headers = {"Authorization": authorization} if authorization else {}

    response = httpx2.post(server + path, json=INITIALIZE, headers=headers)

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize("path", ["/mcp", "/mcp/"])
async def test_works_on_a_public_hostname(server, path):
    # The SDK's default settings answer 421 here, which would only show up once deployed.
    headers = {
        "Authorization": f"Bearer {get_token(server)}",
        "Accept": "application/json, text/event-stream",
        "Host": "twiggy.example.com",
        "Origin": "https://inspector.example.com",
    }

    response = httpx2.post(server + path, json=INITIALIZE, headers=headers)

    assert response.status_code == 200
    assert response.json()["result"]["serverInfo"]["name"] == "twiggy"


async def test_new_user_has_an_empty_cart(server):
    result = await call(server, get_token(server), lambda c: c.call_tool("view_cart", {}))

    assert result.structured_content == {
        "restaurant_id": None,
        "restaurant_name": None,
        "items": [],
        "total": 0,
    }


async def test_parallel_users_see_only_their_own_cart(server, database_url):
    tokens = {get_token(server): quantity for quantity in range(1, 9)}
    for token, quantity in tokens.items():
        fill_cart(database_url, token, server, quantity)
    totals = {}

    async def read_total(token, mode):
        result = await call(server, token, lambda c: c.call_tool("view_cart", {}), mode)
        totals[token, mode] = result.structured_content["total"]

    async with anyio.create_task_group() as group:
        for token in tokens:
            for mode in ("legacy", "2026-07-28"):
                group.start_soon(read_total, token, mode)

    assert totals == {
        (token, mode): 343 * quantity
        for token, quantity in tokens.items()
        for mode in ("legacy", "2026-07-28")
    }


@pytest.mark.parametrize(
    "arguments",
    [{"dish_id": "D0001", "quantity": 2}, {"dishId": "D0001", "qty": 2}, {"item_id": "D0001"}],
)
async def test_common_argument_names_are_accepted(server, arguments):
    result = await call(server, get_token(server), lambda c: c.call_tool("add_to_cart", arguments))

    assert "validation error" not in result.content[0].text


@pytest.mark.parametrize("arguments", [{}, {"dish_id": "D0001", "quantity": 51}])
async def test_bad_arguments_are_refused(server, arguments):
    result = await call(server, get_token(server), lambda c: c.call_tool("add_to_cart", arguments))

    assert result.is_error
    assert "validation error" in result.content[0].text
