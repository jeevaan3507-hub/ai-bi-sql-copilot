# Power BI Companion Kit

1. Run `python -m src.seed_data` to generate `data/analytics_warehouse.db` (or export tables to CSV).
2. Connect Power BI Desktop using SQLite ODBC (or CSV folder connector).
3. Create 1-to-many star-schema relationships from `dim_regions`, `dim_products`, and `dim_customers` to `fct_orders` and `fct_subscriptions`.
4. Copy the measures in `dax_measures.dax` into a `_Measures` table to build Executive KPI, Regional Margin, and Churn pages.
