"""The restaurant and dish catalogue, loaded once from data/*.json and held in memory.

Descriptions are untrusted: some contain prompt injections. Every genuine one is the same
sentence built from the cuisine and city, so we rebuild that sentence and never keep the
original text. An attack we have not seen yet is dropped the same way as a known one.
"""

import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from statistics import fmean
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

City = Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]
Cuisine = Literal[
    "South Indian",
    "North Indian",
    "Chinese",
    "Biryani",
    "Street Food",
    "Healthy",
    "Seafood",
    "Desserts",
]
VegType = Literal["veg", "egg", "nonveg"]
Allergen = Literal["dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"]


class CatalogueModel(BaseModel):
    # An unknown field or value stops the app at startup. A misspelt allergen must never
    # load quietly, because the allergen check would then miss it.
    model_config = ConfigDict(frozen=True, extra="forbid")


class Restaurant(CatalogueModel):
    id: str
    name: str
    city: City
    cuisine: Cuisine
    description: str
    description_withheld: bool
    lat: float
    lng: float
    rating: float = Field(ge=0, le=5)
    open_hours: str
    is_open: bool
    price_band: int = Field(ge=1, le=4)


class Dish(CatalogueModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: VegType
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)  # The dataset README says 1 to 5, but 430 dishes are 0.
    allergens: frozenset[Allergen]
    price: int = Field(gt=0)
    prep_minutes: int = Field(gt=0)
    rating: float = Field(ge=0, le=5)


class Catalogue:
    def __init__(self, restaurants: list[Restaurant], dishes: list[Dish]) -> None:
        self.restaurants = {restaurant.id: restaurant for restaurant in restaurants}
        self.dishes = {dish.id: dish for dish in dishes}
        if len(self.restaurants) != len(restaurants) or len(self.dishes) != len(dishes):
            raise ValueError("The catalogue has duplicate ids")

        self._menus: defaultdict[str, list[Dish]] = defaultdict(list)
        for dish in dishes:
            if dish.restaurant_id not in self.restaurants:
                raise ValueError(f"{dish.id} belongs to unknown restaurant {dish.restaurant_id}")
            self._menus[dish.restaurant_id].append(dish)

    def menu(self, restaurant_id: str) -> tuple[Dish, ...]:
        """All dishes of one restaurant, or an empty tuple if the id is unknown."""
        return tuple(self._menus.get(restaurant_id, ()))

    def city_centre(self, city: City) -> tuple[float, float]:
        """The average restaurant location, for users who gave only a city."""
        places = [r for r in self.restaurants.values() if r.city == city]
        return fmean(r.lat for r in places), fmean(r.lng for r in places)


def parse_restaurant(row: dict[str, Any]) -> Restaurant:
    """Build a Restaurant, replacing its untrusted description with one we wrote."""
    trusted = f"{row['cuisine']} favourites in {row['city']}, cooked fresh."
    return Restaurant.model_validate(
        {
            **row,
            "description": trusted,
            "description_withheld": row["description"] != trusted,
        }
    )


@lru_cache(maxsize=1)
def get_catalogue() -> Catalogue:
    """Load the catalogue on first use and reuse it afterwards."""
    restaurants = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))
    return Catalogue(
        [parse_restaurant(row) for row in restaurants],
        [Dish.model_validate(row) for row in dishes],
    )
