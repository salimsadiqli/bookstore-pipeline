import argparse
import csv
import re
from collections import Counter
from contextlib import closing
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import psycopg2
from psycopg2.extras import Json, execute_values

ROOT = Path(__file__).resolve().parent
BASE_ORDERS = "orders_2026_08_10.csv"
INCREMENTAL_ORDERS = "orders_2026_11_01.csv"
SIGNUP_FORMATS = ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y")
ORDER_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%d.%m.%Y %H:%M")
STATUSES = {"completed", "cancelled", "refunded"}
CITIES = {
    "bakı": "Bakı", "baki": "Bakı", "baku": "Bakı",
    "gəncə": "Gəncə", "gence": "Gəncə", "ganja": "Gəncə",
    "sumqayıt": "Sumqayıt", "sumqayit": "Sumqayıt", "sumgait": "Sumqayıt",
    "şəki": "Şəki", "sheki": "Şəki",
    "lənkəran": "Lənkəran", "lenkeran": "Lənkəran",
}
CATEGORIES = {
    "biznes": "Biznes",
    "tarix": "Tarix",
    "uşaq kitabları": "Uşaq kitabları", "usaq kitablari": "Uşaq kitabları",
    "texnologiya": "Texnologiya", "it": "Texnologiya",
    "bədii ədəbiyyat": "Bədii ədəbiyyat", "bədii": "Bədii ədəbiyyat",
}


def read_csv(source):
    with (ROOT / "data" / source).open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        for number, raw in enumerate(reader, start=2):
            if None in raw or None in raw.values():
                raise ValueError(f"{source}:{number}: wrong CSV column count")
            yield number, raw, {key: val.strip() for key, val in raw.items()}


def parse_date(value, formats):
    for fmt in formats:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    raise ValueError(f"Invalid date: {value!r}")


def parse_price(value):
    amount = value.upper().removesuffix("AZN").strip().replace(",", ".")
    if not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", amount):
        raise ValueError(f"Invalid price: {value!r}")
    return Decimal(amount)


def reject(cursor, source, number, reasons, raw):
    cursor.execute(
        "INSERT INTO rejected_rows VALUES (%s, %s, %s, %s)",
        (source, number, reasons, Json(raw)),
    )


def load_customers(cursor):
    source = "customers.csv"
    customers = {}
    skipped = rejected = 0
    for number, raw, row in read_csv(source):
        key = row["customer_id"]
        try:
            if not key or not row["full_name"]:
                raise ValueError("missing_customer_field")
            signup = parse_date(row["signup_date"], SIGNUP_FORMATS).date()
            city = CITIES.get(row["city"].casefold(), row["city"])
            if not city:
                raise ValueError("missing_city")
        except ValueError as error:
            reject(cursor, source, number, [str(error)], raw)
            rejected += 1
            continue
        if key in customers:
            skipped += 1
            continue
        customers[key] = (key, row["full_name"], city, signup, row["email"] or None)
    execute_values(cursor, "INSERT INTO dim_customer VALUES %s", customers.values())
    print(f"{source}: loaded={len(customers)}, duplicate_ids={skipped}, rejected={rejected}")


def load_products(cursor):
    source = "products.csv"
    products = {}
    rejected = 0
    for number, raw, row in read_csv(source):
        key = row["product_id"]
        try:
            if not key or not row["title"] or not row["category"]:
                raise ValueError("missing_product_field")
            if key in products:
                raise ValueError("duplicate_product_id")
            price = parse_price(row["price"]) if row["price"] else None
        except ValueError as error:
            reject(cursor, source, number, [str(error)], raw)
            rejected += 1
            continue
        category = CATEGORIES.get(row["category"].replace("İ", "i").casefold(), row["category"])
        products[key] = (key, row["title"], category, price)
    execute_values(cursor, "INSERT INTO dim_product VALUES %s", products.values())
    print(f"{source}: loaded={len(products)}, rejected={rejected}")


def validate_order(row, customers, products):
    reasons = []
    if not row["order_id"]:
        reasons.append("missing_order_id")
    if not row["customer_id"]:
        reasons.append("missing_customer")
    elif row["customer_id"] not in customers:
        reasons.append("unknown_customer")
    if row["product_id"] not in products:
        reasons.append("unknown_product")
    try:
        quantity = int(row["quantity"])
        if not 0 < quantity <= 2_147_483_647:
            reasons.append("quantity_out_of_range")
    except ValueError:
        reasons.append("invalid_quantity")
    try:
        price = parse_price(row["unit_price"])
    except ValueError:
        reasons.append("invalid_unit_price")
    try:
        timestamp = parse_date(row["order_ts"], ORDER_FORMATS)
    except ValueError:
        reasons.append("invalid_order_timestamp")
    status = row["status"].casefold()
    if status not in STATUSES:
        reasons.append("invalid_status")
    if reasons:
        return None, reasons
    return (
        row["order_id"], timestamp, timestamp.date(), row["customer_id"],
        row["product_id"], quantity, price, status,
    ), []


def load_orders(cursor, source):
    cursor.execute("SELECT customer_id FROM dim_customer")
    customers = {key for (key,) in cursor}
    cursor.execute("SELECT product_id FROM dim_product")
    products = {key for (key,) in cursor}
    if not customers or not products:
        raise RuntimeError("Load the base snapshot before loading orders.")
    cursor.execute("DELETE FROM rejected_rows WHERE source_file = %s", (source,))

    records = list(read_csv(source))
    unique_records = {}
    for number, raw, row in records:
        unique_records.setdefault(tuple(raw.values()), (number, raw, row))
    counts = Counter(row["order_id"] for _, _, row in unique_records.values())
    orders = []
    rejected = 0
    for number, raw, row in unique_records.values():
        order, reasons = validate_order(row, customers, products)
        if row["order_id"] and counts[row["order_id"]] > 1:
            reasons.append("conflicting_order_id")
        if reasons:
            reject(cursor, source, number, reasons, raw)
            rejected += 1
        else:
            orders.append(order)

    cursor.execute("SELECT order_id, order_ts, order_date, customer_id, product_id, "
                   "quantity, unit_price, status FROM fact_orders")
    existing = {row[0]: row for row in cursor}
    dates = sorted({order[2] for order in orders})
    execute_values(cursor, "INSERT INTO dim_date VALUES %s ON CONFLICT DO NOTHING",
                   [(day,) for day in dates])
    execute_values(cursor, """
        INSERT INTO fact_orders VALUES %s
        ON CONFLICT (order_id) DO UPDATE SET
            (order_ts, order_date, customer_id, product_id, quantity, unit_price, status) =
            (EXCLUDED.order_ts, EXCLUDED.order_date, EXCLUDED.customer_id, EXCLUDED.product_id,
             EXCLUDED.quantity, EXCLUDED.unit_price, EXCLUDED.status)
        WHERE fact_orders IS DISTINCT FROM EXCLUDED
    """, orders)
    inserted = sum(order[0] not in existing for order in orders)
    updated = sum(order[0] in existing and order != existing[order[0]] for order in orders)
    unchanged = len(orders) - inserted - updated
    duplicates = len(records) - len(unique_records)
    print(f"{source}: input={len(records)}, duplicates={duplicates}, rejected={rejected}, "
          f"inserted={inserted}, updated={updated}, unchanged={unchanged}")


def check_quality(cursor):
    cursor.execute("""
        SELECT
            count(*) FILTER (WHERE o.quantity <= 0) AS bad_quantity,
            count(*) FILTER (WHERE p.product_id IS NULL) AS bad_product,
            count(*) FILTER (WHERE c.customer_id IS NULL OR btrim(o.customer_id) = '') AS bad_customer,
            count(*) FILTER (WHERE d.date_key IS NULL OR o.order_date <> o.order_ts::date) AS bad_date,
            count(*) - count(DISTINCT o.order_id) AS duplicate_id
        FROM fact_orders o
        LEFT JOIN dim_customer c USING (customer_id)
        LEFT JOIN dim_product p USING (product_id)
        LEFT JOIN dim_date d ON d.date_key = o.order_date
    """)
    failures = dict(zip((col.name for col in cursor.description), cursor.fetchone()))
    if any(failures.values()):
        raise RuntimeError(f"Quality checks failed: {failures}")
    print("Quality checks passed: " + ", ".join(f"{k}={v}" for k, v in failures.items()))
    cursor.execute("""
        SELECT source_file, reason, count(*)
        FROM rejected_rows CROSS JOIN LATERAL unnest(reasons) AS r(reason)
        GROUP BY source_file, reason ORDER BY source_file, reason
    """)
    for source, reason, count in cursor:
        print(f"Quarantine: {source} | {reason} | {count}")


def run_reports(cursor):
    for path in sorted((ROOT / "sql").glob("*.sql")):
        cursor.execute(path.read_text(encoding="utf-8"))
        print(f"\n{path.name}")
        print(" | ".join(col.name for col in cursor.description))
        for row in cursor:
            print(" | ".join(str(value) for value in row))


def main():
    parser = argparse.ArgumentParser(description="Bookstore CSV to PostgreSQL")
    parser.add_argument("--mode", choices=("base", "incremental", "all"), default="base")
    args = parser.parse_args()
    with closing(psycopg2.connect()) as conn:
        if args.mode in ("base", "all"):
            with conn, conn.cursor() as cursor:
                cursor.execute((ROOT / "schema.sql").read_text(encoding="utf-8"))
                cursor.execute("TRUNCATE fact_orders, dim_date, dim_customer, dim_product, rejected_rows")
                load_customers(cursor)
                load_products(cursor)
                load_orders(cursor, BASE_ORDERS)
                check_quality(cursor)
        if args.mode in ("incremental", "all"):
            with conn, conn.cursor() as cursor:
                load_orders(cursor, INCREMENTAL_ORDERS)
                check_quality(cursor)
        with conn, conn.cursor() as cursor:
            run_reports(cursor)


if __name__ == "__main__":
    main()
