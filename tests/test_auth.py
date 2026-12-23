from concurrent.futures import ThreadPoolExecutor

import pytest

from app.catalogue import get_catalogue
from app.db import connect

PROFILE = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}


def get_token(client, **changes):
    response = client.post("/api/eval/token", json={**PROFILE, **changes})
    assert response.status_code == 200, response.text
    return response.json()["token"]


def get_me(client, token):
    return client.get("/api/me", headers={"Authorization": f"Bearer {token}"})


# Issuing a token


def test_response_has_the_shape_the_brief_requires(client):
    response = client.post("/api/eval/token", json=PROFILE)

    assert response.status_code == 200
    assert list(response.json()) == ["token"]


def test_token_belongs_to_a_user_with_that_profile(client):
    me = get_me(client, get_token(client)).json()

    assert {key: me[key] for key in PROFILE} == PROFILE
    assert me["is_eval"] is True


def test_every_call_creates_a_fresh_user(client):
    first, second = get_token(client), get_token(client)

    assert get_me(client, first).json()["id"] != get_me(client, second).json()["id"]


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_every_diet_in_the_brief_is_accepted(client, diet):
    assert get_me(client, get_token(client, diet=diet)).json()["diet"] == diet


def test_budget_and_allergens_are_optional(client):
    # Most of the organizers' sample intents have no budget.
    response = client.post("/api/eval/token", json={"diet": "veg", "city": "Pune"})

    me = get_me(client, response.json()["token"]).json()
    assert me["budget"] is None
    assert me["allergens"] == []


def test_harmless_spelling_differences_are_accepted(client):
    token = get_token(client, allergens=["Tree Nut", "tree-nut", " PEANUT "], city="bengaluru")

    me = get_me(client, token).json()
    assert sorted(me["allergens"]) == ["peanut", "tree_nut"]
    assert me["city"] == "Bengaluru"


@pytest.mark.parametrize(
    "bad_value",
    [
        {"allergens": ["peanut", "kiwi"]},
        {"allergens": "peanut"},
        {"diet": "vegan"},
        {"city": "Kolkata"},
        {"budget": 0},
    ],
)
def test_unknown_values_are_refused_not_ignored(client, bad_value):
    response = client.post("/api/eval/token", json={**PROFILE, **bad_value})

    assert response.status_code == 422


def test_user_without_an_address_lives_near_the_restaurants(client):
    me = get_me(client, get_token(client, city="Mumbai")).json()

    places = [r for r in get_catalogue().restaurants.values() if r.city == "Mumbai"]
    assert min(r.lat for r in places) < me["lat"] < max(r.lat for r in places)
    assert min(r.lng for r in places) < me["lng"] < max(r.lng for r in places)


# Using a token


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer "},
        {"Authorization": "Bearer not-a-real-token"},
        {"Authorization": "Basic dXNlcjpwYXNz"},
    ],
)
def test_bad_credentials_get_401(client, headers):
    response = client.get("/api/me", headers=headers)

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_expired_token_gets_401(client, database_url):
    token = get_token(client)
    with connect(database_url) as conn:
        conn.execute("update api_tokens set expires_at = now()")

    assert get_me(client, token).status_code == 401


def test_database_never_holds_the_token(client, database_url):
    token = get_token(client)

    with connect(database_url) as conn:
        row = conn.execute("select t::text as everything from api_tokens t").fetchone()
    assert token not in row["everything"]


def test_parallel_users_never_see_each_other(client):
    cities = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"] * 4

    def round_trip(city):
        return get_me(client, get_token(client, city=city)).json()["city"]

    with ThreadPoolExecutor(8) as pool:
        assert list(pool.map(round_trip, cities)) == cities
