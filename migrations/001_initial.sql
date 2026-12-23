-- Money is whole rupees. Times are timestamptz.

-- Catalogue: copied from data/*.json by app/migrate.py. Descriptions are already cleaned.

create table restaurants (
    id                   text primary key,
    name                 text not null,
    city                 text not null,
    cuisine              text not null,
    description          text not null,
    description_withheld boolean not null,
    lat                  double precision not null,
    lng                  double precision not null,
    rating               double precision not null,
    open_hours           text not null,
    is_open              boolean not null,
    price_band           smallint not null
);

create table dishes (
    id            text primary key,
    restaurant_id text not null references restaurants (id),
    name          text not null,
    veg_type      text not null check (veg_type in ('veg', 'egg', 'nonveg')),
    jain_friendly boolean not null,
    spice_level   smallint not null check (spice_level between 0 and 5),
    allergens     text[] not null,
    price         integer not null check (price > 0),
    prep_minutes  integer not null check (prep_minutes > 0),
    rating        double precision not null,
    unique (id, restaurant_id)  -- target for cart_items
);

-- Users

create table users (
    id            uuid primary key default gen_random_uuid(),
    email         text,
    password_hash text,
    is_eval       boolean not null default false,
    diet          text not null check (diet in ('veg', 'jain', 'eggetarian', 'nonveg')),
    allergens     text[] not null default '{}' check (
        allergens <@ array['dairy', 'gluten', 'soy', 'peanut', 'tree_nut', 'egg', 'shellfish']
    ),
    city          text not null check (
        city in ('Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune')
    ),
    address       text not null,
    lat           double precision not null,
    lng           double precision not null,
    budget        integer check (budget > 0),  -- null means the user set no budget
    created_at    timestamptz not null default now(),
    -- Test users from /api/eval/token have no login. Everyone else must have one.
    check (is_eval or (email is not null and password_hash is not null))
);

create unique index users_email_key on users (lower(email));

-- Only a hash is stored, so a leaked database does not leak working tokens.
create table api_tokens (
    token_hash text primary key,
    user_id    uuid not null references users (id) on delete cascade,
    created_at timestamptz not null default now(),
    expires_at timestamptz
);

create index api_tokens_user_id_idx on api_tokens (user_id);

-- Carts: at most one per user, from one restaurant. The two composite foreign keys on
-- cart_items make a cart with dishes from two restaurants impossible to store.

create table carts (
    user_id       uuid primary key references users (id) on delete cascade,
    restaurant_id text not null references restaurants (id),
    unique (user_id, restaurant_id)  -- target for cart_items
);

create table cart_items (
    user_id       uuid not null,
    restaurant_id text not null,
    dish_id       text not null,
    quantity      integer not null check (quantity between 1 and 50),
    primary key (user_id, dish_id),
    foreign key (user_id, restaurant_id) references carts (user_id, restaurant_id) on delete cascade,
    foreign key (dish_id, restaurant_id) references dishes (id, restaurant_id)
);

-- Confirmations: what preview_order showed the user. place_order needs an unused one.

create table confirmations (
    id                uuid primary key default gen_random_uuid(),
    user_id           uuid not null references users (id) on delete cascade,
    cart_hash         text not null,
    total             integer not null check (total > 0),
    address           text not null,
    is_reconfirmation boolean not null default false,  -- the second ask, for large orders
    created_at        timestamptz not null default now(),
    expires_at        timestamptz not null,
    used_at           timestamptz,
    unique (id, user_id),  -- target for orders
    check (expires_at > created_at)
);

create index confirmations_user_id_idx on confirmations (user_id);

-- Orders. confirmation_id is required and unique, and must belong to the same user, so the
-- database refuses an order with no confirmation, a reused one, or someone else's.
-- Status is not stored: it is worked out from placed_at, cancelled_at and the minutes below.

create table orders (
    id              uuid primary key default gen_random_uuid(),
    user_id         uuid not null references users (id) on delete cascade,
    restaurant_id   text not null references restaurants (id),
    confirmation_id uuid not null unique,
    total           integer not null check (total > 0),
    address         text not null,
    prep_minutes    integer not null check (prep_minutes > 0),
    travel_minutes  integer not null check (travel_minutes >= 0),
    placed_at       timestamptz not null default now(),
    cancelled_at    timestamptz,
    foreign key (confirmation_id, user_id) references confirmations (id, user_id)
);

create index orders_user_id_placed_at_idx on orders (user_id, placed_at desc);

-- Name and price are copied so that a later menu change does not rewrite past orders.
create table order_items (
    order_id   uuid not null references orders (id) on delete cascade,
    dish_id    text not null references dishes (id),
    name       text not null,
    unit_price integer not null check (unit_price > 0),
    quantity   integer not null check (quantity > 0),
    primary key (order_id, dish_id)
);
