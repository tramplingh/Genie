"""Rules the database enforces itself, whatever the Python code does."""

from typing import get_args

import pytest
from psycopg import errors

from app.catalogue import Allergen, City
from app.migrate import migrate


def add_user(conn, **overrides):
    user = {
        "email": None,
        "password_hash": None,
        "is_eval": True,
        "diet": "veg",
        "allergens": [],
        "city": "Pune",
        **overrides,
    }
    return conn.execute(
        """
        insert into users
            (email, password_hash, is_eval, diet, allergens, city, address, lat, lng)
        values
            (%(email)s, %(password_hash)s, %(is_eval)s, %(diet)s, %(allergens)s, %(city)s,
             '1 Test Road', 18.5, 73.8)
        returning id
        """,
        user,
    ).fetchone()["id"]


def add_confirmation(conn, user_id):
    return conn.execute(
        """
        insert into confirmations (user_id, cart_hash, total, address, expires_at)
        values (%s, 'hash', 343, '1 Test Road', now() + interval '10 minutes')
        returning id
        """,
        (user_id,),
    ).fetchone()["id"]


def add_order(conn, user_id, confirmation_id):
    conn.execute(
        """
        insert into orders
            (user_id, restaurant_id, confirmation_id, total, address, prep_minutes, travel_minutes)
        values (%s, 'R001', %s, 343, '1 Test Road', 10, 15)
        """,
        (user_id, confirmation_id),
    )


def add_cart(conn, user_id, restaurant_id):
    conn.execute(
        "insert into carts (user_id, restaurant_id) values (%s, %s)", (user_id, restaurant_id)
    )


def add_cart_item(conn, user_id, restaurant_id, dish_id, quantity=1):
    conn.execute(
        """
        insert into cart_items (user_id, restaurant_id, dish_id, quantity)
        values (%s, %s, %s, %s)
        """,
        (user_id, restaurant_id, dish_id, quantity),
    )


def count(conn, table):
    return conn.execute(f"select count(*) as n from {table}").fetchone()["n"]


# Migration


def test_migrating_again_changes_nothing(conn):
    assert migrate(conn) == []
    assert count(conn, "restaurants") == 120
    assert count(conn, "dishes") == 3000


def test_migrating_repairs_a_changed_dish(conn):
    conn.execute("update dishes set price = 1, allergens = '{}' where id = 'D0003'")

    migrate(conn)

    dish = conn.execute("select price, allergens from dishes where id = 'D0003'").fetchone()
    assert dish == {"price": 343, "allergens": ["gluten", "tree_nut"]}


def test_injected_text_never_reaches_the_database(conn):
    rows = conn.execute(
        "select distinct replace(replace(description, cuisine, ''), city, '') as d from restaurants"
    ).fetchall()

    assert rows == [{"d": " favourites in , cooked fresh."}]


# Users


def test_every_city_and_allergen_in_the_catalogue_is_accepted(conn):
    for city in get_args(City):
        add_user(conn, city=city, allergens=list(get_args(Allergen)))


@pytest.mark.parametrize(
    "bad_value",
    [
        {"diet": "vegan"},
        {"allergens": ["peanuts"]},
        {"city": "Kolkata"},
        {"is_eval": False},  # A real user without a login
    ],
)
def test_invalid_users_are_refused(conn, bad_value):
    with pytest.raises(errors.CheckViolation):
        add_user(conn, **bad_value)


def test_email_is_unique_whatever_the_case(conn):
    add_user(conn, is_eval=False, email="asha@example.com", password_hash="x")

    with pytest.raises(errors.UniqueViolation):
        add_user(conn, is_eval=False, email="Asha@Example.com", password_hash="x")


# Carts


def test_cart_cannot_hold_dishes_from_two_restaurants(conn):
    user_id = add_user(conn)
    add_cart(conn, user_id, "R001")
    add_cart_item(conn, user_id, "R001", "D0001")

    with pytest.raises(errors.ForeignKeyViolation), conn.transaction():
        add_cart_item(conn, user_id, "R002", "D0026")  # Correct restaurant for the dish
    with pytest.raises(errors.ForeignKeyViolation):
        add_cart_item(conn, user_id, "R001", "D0026")  # Claims the cart's restaurant


@pytest.mark.parametrize("quantity", [0, -1, 51])
def test_cart_quantity_has_limits(conn, quantity):
    user_id = add_user(conn)
    add_cart(conn, user_id, "R001")

    with pytest.raises(errors.CheckViolation):
        add_cart_item(conn, user_id, "R001", "D0001", quantity)


# Orders


def test_order_needs_a_confirmation(conn):
    with pytest.raises(errors.NotNullViolation):
        add_order(conn, add_user(conn), None)


def test_confirmation_can_be_used_once(conn):
    user_id = add_user(conn)
    confirmation_id = add_confirmation(conn, user_id)
    add_order(conn, user_id, confirmation_id)

    with pytest.raises(errors.UniqueViolation):
        add_order(conn, user_id, confirmation_id)


def test_confirmation_belongs_to_one_user(conn):
    confirmation_id = add_confirmation(conn, add_user(conn))

    with pytest.raises(errors.ForeignKeyViolation):
        add_order(conn, add_user(conn), confirmation_id)


def test_deleting_a_user_removes_only_their_data(conn):
    leaving, staying = add_user(conn), add_user(conn)
    for user_id in (leaving, staying):
        add_cart(conn, user_id, "R001")
        add_cart_item(conn, user_id, "R001", "D0001")
        add_order(conn, user_id, add_confirmation(conn, user_id))

    conn.execute("delete from users where id = %s", (leaving,))

    for table in ("users", "carts", "cart_items", "confirmations", "orders"):
        assert count(conn, table) == 1, table
