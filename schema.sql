CREATE TABLE IF NOT EXISTS dim_customer (
    customer_id text PRIMARY KEY,
    full_name text NOT NULL,
    city text NOT NULL,
    signup_date date NOT NULL,
    email text
);

CREATE TABLE IF NOT EXISTS dim_product (
    product_id text PRIMARY KEY,
    title text NOT NULL,
    category text NOT NULL,
    list_price numeric(12, 2) CHECK (list_price >= 0)
);

CREATE TABLE IF NOT EXISTS dim_date (
    date_key date PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS fact_orders (
    order_id text PRIMARY KEY,
    order_ts timestamp NOT NULL,
    order_date date NOT NULL REFERENCES dim_date(date_key),
    customer_id text NOT NULL REFERENCES dim_customer(customer_id),
    product_id text NOT NULL REFERENCES dim_product(product_id),
    quantity integer NOT NULL CHECK (quantity > 0),
    unit_price numeric(12, 2) NOT NULL CHECK (unit_price >= 0),
    status text NOT NULL CHECK (status IN ('completed', 'cancelled', 'refunded')),
    CHECK (order_date = order_ts::date)
);

CREATE TABLE IF NOT EXISTS rejected_rows (
    source_file text NOT NULL,
    source_row integer NOT NULL,
    reasons text[] NOT NULL,
    raw_row jsonb NOT NULL,
    PRIMARY KEY (source_file, source_row)
);
