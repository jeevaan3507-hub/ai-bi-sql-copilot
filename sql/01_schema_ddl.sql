DROP TABLE IF EXISTS fct_orders;
DROP TABLE IF EXISTS fct_subscriptions;
DROP TABLE IF EXISTS dim_customers;
DROP TABLE IF EXISTS dim_products;
DROP TABLE IF EXISTS dim_regions;

CREATE TABLE dim_regions (
    region_id INTEGER PRIMARY KEY,
    region_name TEXT NOT NULL,
    geo_cluster TEXT NOT NULL,
    regional_director TEXT NOT NULL,
    target_discount_cap REAL NOT NULL
);

CREATE TABLE dim_products (
    product_id INTEGER PRIMARY KEY,
    product_name TEXT NOT NULL,
    category TEXT NOT NULL,
    product_type TEXT NOT NULL,
    list_price REAL NOT NULL,
    unit_cost REAL NOT NULL
);

CREATE TABLE dim_customers (
    customer_id INTEGER PRIMARY KEY,
    company_name TEXT NOT NULL,
    segment TEXT NOT NULL,
    industry TEXT NOT NULL,
    acquisition_channel TEXT NOT NULL,
    region_id INTEGER NOT NULL,
    signup_date TEXT NOT NULL,
    FOREIGN KEY (region_id) REFERENCES dim_regions (region_id)
);

CREATE TABLE fct_orders (
    order_id INTEGER PRIMARY KEY,
    order_date TEXT NOT NULL,
    year_month TEXT NOT NULL,
    quarter TEXT NOT NULL,
    customer_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    region_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL,
    list_amount REAL NOT NULL,
    discount_pct REAL NOT NULL,
    net_revenue REAL NOT NULL,
    cogs REAL NOT NULL,
    gross_profit REAL NOT NULL,
    FOREIGN KEY (customer_id) REFERENCES dim_customers (customer_id),
    FOREIGN KEY (product_id) REFERENCES dim_products (product_id),
    FOREIGN KEY (region_id) REFERENCES dim_regions (region_id)
);

CREATE TABLE fct_subscriptions (
    subscription_id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL,
    region_id INTEGER NOT NULL,
    plan_tier TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT,
    status TEXT NOT NULL,
    mrr REAL NOT NULL,
    churn_reason TEXT,
    FOREIGN KEY (customer_id) REFERENCES dim_customers (customer_id),
    FOREIGN KEY (region_id) REFERENCES dim_regions (region_id)
);
