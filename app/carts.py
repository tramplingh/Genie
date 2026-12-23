"""The user's cart."""

from uuid import UUID

from psycopg import Connection
from psycopg.rows import DictRow

from app.schemas import Cart, CartLine


def get_cart(conn: Connection[DictRow], user_id: UUID) -> Cart:
    rows = conn.execute(
        """
        select restaurants.id as restaurant_id, restaurants.name as restaurant_name,
               dishes.id as dish_id, dishes.name, dishes.price as unit_price,
               cart_items.quantity, dishes.price * cart_items.quantity as line_total
        from cart_items
        join dishes on dishes.id = cart_items.dish_id
        join restaurants on restaurants.id = cart_items.restaurant_id
        where cart_items.user_id = %s
        order by dishes.id
        """,
        (user_id,),
    ).fetchall()
    return Cart(
        restaurant_id=rows[0]["restaurant_id"] if rows else None,
        restaurant_name=rows[0]["restaurant_name"] if rows else None,
        items=[CartLine.model_validate(row) for row in rows],
        total=sum(row["line_total"] for row in rows),
    )
