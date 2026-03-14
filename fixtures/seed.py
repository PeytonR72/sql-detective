"""Create and seed the demo DuckDB database for SQL Detective.

Run directly to (re-)create ``fixtures/demo.duckdb``::

    python fixtures/seed.py
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb

DB_PATH = Path(__file__).parent / "demo.duckdb"

_COUNTRIES = ["US", "GB", "DE", "FR", "CA", "AU", "JP", "BR"]
_STATUSES = ["completed", "pending", "refunded", "cancelled"]
_CATEGORIES = ["Electronics", "Clothing", "Home", "Books", "Sports", "Beauty"]
_PRODUCT_NAMES = [
    "Widget A", "Widget B", "Gadget X", "Gadget Y", "Tool Z",
    "Device M", "Device N", "Accessory P", "Accessory Q", "Item R",
    "Item S", "Component T", "Part U", "Module V", "Unit W",
    "Sensor 1", "Sensor 2", "Cable 3", "Cable 4", "Case 5",
    "Stand 6", "Charger 7", "Adapter 8", "Screen 9", "Battery 10",
    "Keyboard 11", "Mouse 12", "Headset 13", "Speaker 14", "Camera 15",
    "Lens 16", "Bag 17", "Shirt 18", "Pants 19", "Shoes 20",
    "Jacket 21", "Hat 22", "Gloves 23", "Socks 24", "Belt 25",
    "Lamp 26", "Chair 27", "Desk 28", "Shelf 29", "Rug 30",
    "Pillow 31", "Blanket 32", "Towel 33", "Frame 34", "Vase 35",
]
_EVENT_TYPES = ["page_view", "add_to_cart", "checkout", "purchase", "signup"]
_PAGES = ["/home", "/products", "/cart", "/checkout", "/account", "/search"]

_rng = random.Random(42)


def seed(conn: duckdb.DuckDBPyConnection) -> None:
    """Drop and recreate all tables, then insert fixture data."""
    _create_tables(conn)
    _insert_customers(conn, n=150)
    _insert_products(conn)
    _insert_orders_and_items(conn, n_orders=600)
    _insert_events(conn, n=2000)
    conn.commit()


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------


def _create_tables(conn: duckdb.DuckDBPyConnection) -> None:
    # Drop in reverse FK order.
    for tbl in ("events", "order_items", "orders", "products", "customers"):
        conn.execute(f"DROP TABLE IF EXISTS {tbl}")

    conn.execute("""
        CREATE TABLE customers (
            customer_id  INTEGER PRIMARY KEY,
            name         VARCHAR NOT NULL,
            email        VARCHAR NOT NULL,
            country      VARCHAR NOT NULL,
            created_at   DATE NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE products (
            product_id  INTEGER PRIMARY KEY,
            name        VARCHAR NOT NULL,
            category    VARCHAR NOT NULL,
            price       DECIMAL(10, 2) NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE orders (
            order_id      INTEGER PRIMARY KEY,
            customer_id   INTEGER NOT NULL,
            order_date    DATE NOT NULL,
            total_amount  DECIMAL(12, 2) NOT NULL,
            status        VARCHAR NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE order_items (
            order_item_id  INTEGER PRIMARY KEY,
            order_id       INTEGER NOT NULL,
            product_id     INTEGER NOT NULL,
            quantity       INTEGER NOT NULL,
            unit_price     DECIMAL(10, 2) NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE events (
            event_id     INTEGER PRIMARY KEY,
            customer_id  INTEGER,
            event_type   VARCHAR NOT NULL,
            event_date   TIMESTAMP NOT NULL,
            page         VARCHAR
        )
    """)


# ---------------------------------------------------------------------------
# Data insertion
# ---------------------------------------------------------------------------


def _insert_customers(conn: duckdb.DuckDBPyConnection, n: int) -> None:
    # Spread sign-ups across the last 4 years so "this year" / "last year" have data.
    start = date.today() - timedelta(days=4 * 365)
    rows = [
        (
            i,
            f"Customer {i}",
            f"customer{i}@example.com",
            _rng.choice(_COUNTRIES),
            (start + timedelta(days=_rng.randint(0, 4 * 365))).isoformat(),
        )
        for i in range(1, n + 1)
    ]
    conn.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?)", rows)


def _insert_products(conn: duckdb.DuckDBPyConnection) -> None:
    rows = [
        (i, name, _rng.choice(_CATEGORIES), round(_rng.uniform(4.99, 299.99), 2))
        for i, name in enumerate(_PRODUCT_NAMES, start=1)
    ]
    conn.executemany("INSERT INTO products VALUES (?, ?, ?, ?)", rows)


def _insert_orders_and_items(conn: duckdb.DuckDBPyConnection, n_orders: int) -> None:
    order_rows: list[tuple] = []
    item_rows: list[tuple] = []
    item_id = 1
    # Spread orders across the last 2 years so "last month" / "this year" have data.
    start = date.today() - timedelta(days=2 * 365)

    for order_id in range(1, n_orders + 1):
        customer_id = _rng.randint(1, 150)
        order_date = start + timedelta(days=_rng.randint(0, 2 * 365))
        status = _rng.choice(_STATUSES)
        n_items = _rng.randint(1, 5)
        total = 0.0

        for _ in range(n_items):
            product_id = _rng.randint(1, len(_PRODUCT_NAMES))
            quantity = _rng.randint(1, 4)
            price = round(_rng.uniform(4.99, 299.99), 2)
            total += round(price * quantity, 2)
            item_rows.append((item_id, order_id, product_id, quantity, price))
            item_id += 1

        order_rows.append(
            (order_id, customer_id, order_date.isoformat(), round(total, 2), status)
        )

    conn.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?)", order_rows)
    conn.executemany("INSERT INTO order_items VALUES (?, ?, ?, ?, ?)", item_rows)


def _insert_events(conn: duckdb.DuckDBPyConnection, n: int) -> None:
    # Mirror the orders window so event data is also current.
    base_dt = datetime.combine(date.today() - timedelta(days=2 * 365), datetime.min.time())
    rows = [
        (
            i,
            _rng.randint(1, 150) if _rng.random() > 0.2 else None,
            _rng.choice(_EVENT_TYPES),
            (
                base_dt
                + timedelta(
                    days=_rng.randint(0, 700),
                    hours=_rng.randint(0, 23),
                    minutes=_rng.randint(0, 59),
                )
            ).isoformat(sep=" "),
            _rng.choice(_PAGES),
        )
        for i in range(1, n + 1)
    ]
    conn.executemany("INSERT INTO events VALUES (?, ?, ?, ?, ?)", rows)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print(f"Seeding {DB_PATH} …")
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(str(DB_PATH))
    seed(conn)
    conn.close()
    print("Done.")
