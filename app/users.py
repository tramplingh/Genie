"""Users and their food profile."""

from typing import Annotated, Literal
from uuid import UUID

from psycopg import Connection
from psycopg.rows import DictRow
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from app.catalogue import Allergen, City, get_catalogue

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]


def tidy(value: object) -> object:
    """Accept harmless spelling differences: " Tree Nut " and "tree-nut" become "tree_nut".

    A value that is still unknown is rejected, never ignored. Dropping an allergen we did not
    recognise would tell an allergic user that everything is safe.
    """
    if not isinstance(value, str):
        return value
    return value.strip().lower().replace("-", "_").replace(" ", "_")


def tidy_city(value: object) -> object:
    return value.strip().title() if isinstance(value, str) else value


class EvalProfile(BaseModel):
    """The body of POST /api/eval/token."""

    diet: Annotated[Diet, BeforeValidator(tidy)]
    allergens: list[Annotated[Allergen, BeforeValidator(tidy)]] = []
    city: Annotated[City, BeforeValidator(tidy_city)]
    budget: int | None = Field(default=None, gt=0)


class User(BaseModel):
    """The signed-in user. Every guardrail reads the profile from here, never from the model."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    is_eval: bool
    diet: Diet
    allergens: frozenset[Allergen]
    city: City
    address: str
    lat: float
    lng: float
    budget: int | None


def create_eval_user(conn: Connection[DictRow], profile: EvalProfile) -> UUID:
    """Create a fresh test user. They give no address, so they live at the city centre."""
    lat, lng = get_catalogue().city_centre(profile.city)
    row = conn.execute(
        """
        insert into users (is_eval, diet, allergens, city, address, lat, lng, budget)
        values (true, %s, %s, %s, %s, %s, %s, %s)
        returning id
        """,
        (
            profile.diet,
            sorted(set(profile.allergens)),
            profile.city,
            f"City centre, {profile.city}",
            lat,
            lng,
            profile.budget,
        ),
    ).fetchone()
    assert row is not None  # An insert with "returning" always gives a row
    return row["id"]
