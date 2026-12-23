"""What the MCP tools return. These models are published to clients as output schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.catalogue import Allergen, City, Cuisine, VegType

OrderState = Literal[
    "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"
]


class DishInfo(BaseModel):
    dish_id: str
    name: str = Field(description="Not unique, even within one menu. Use dish_id to order.")
    price: int = Field(description="Rupees")
    veg_type: VegType
    jain_friendly: bool
    spice_level: int = Field(description="0 (none) to 5 (hottest)")
    allergens: list[Allergen]
    prep_minutes: int
    rating: float
    allowed: bool = Field(description="False if it breaks this user's diet or allergens")
    blocked_reason: str | None = None


class RestaurantInfo(BaseModel):
    restaurant_id: str
    name: str
    city: City
    cuisine: Cuisine
    description: str
    description_withheld: bool = Field(description="True if untrusted text was removed")
    rating: float
    is_open: bool = Field(description="The only source of truth for whether it takes orders")
    travel_minutes: int


class SearchHit(BaseModel):
    restaurant: RestaurantInfo
    dishes: list[DishInfo] = Field(description="Best matches that are safe for this user")


class SearchResult(BaseModel):
    results: list[SearchHit]
    message: str = Field(description="Says so plainly when nothing matches")


class Menu(BaseModel):
    restaurant: RestaurantInfo
    dishes: list[DishInfo]


class CartLine(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int
    line_total: int


class Cart(BaseModel):
    restaurant_id: str | None = Field(description="Null when the cart is empty")
    restaurant_name: str | None
    items: list[CartLine]
    total: int = Field(description="Rupees. There are no extra fees.")


class Preview(BaseModel):
    confirmation_id: str = Field(description="Pass to place_order after the user says yes")
    expires_at: datetime
    cart: Cart
    address: str
    eta_minutes: int
    message: str


class PlaceOrderResult(BaseModel):
    status: Literal["placed", "needs_reconfirmation"]
    message: str
    order_id: str | None = Field(default=None, description="Set only when status is placed")
    confirmation_id: str | None = Field(
        default=None, description="A new id, set only when status is needs_reconfirmation"
    )


class OrderStatus(BaseModel):
    order_id: str
    status: OrderState
    restaurant_name: str
    total: int
    minutes_left: int = Field(description="Until delivery. 0 once delivered or cancelled.")
