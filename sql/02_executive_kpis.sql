-- Executive Business Analytics SQL Suite (CTEs & Window Functions)
-- Compatible with SQLite, and easily adaptable to PostgreSQL / Snowflake / DuckDB.

-- 1. Regional Revenue, Margin & Discount Cap Compliance
SELECT r.region_name,
       r.geo_cluster,
       COUNT(DISTINCT o.customer_id) AS active_customers,
       COUNT(o.order_id) AS total_orders,
       ROUND(SUM(o.net_revenue), 2) AS net_revenue,
       ROUND(SUM(o.gross_profit), 2) AS gross_profit,
       ROUND(100.0 * SUM(o.gross_profit) / NULLIF(SUM(o.net_revenue), 0), 2) AS gross_margin_pct,
       ROUND(100.0 * AVG(o.discount_pct), 2) AS avg_discount_pct,
       ROUND(100.0 * r.target_discount_cap, 2) AS target_cap_pct
FROM fct_orders o
JOIN dim_regions r ON o.region_id = r.region_id
GROUP BY r.region_name, r.geo_cluster, r.target_discount_cap
ORDER BY net_revenue DESC;

-- 2. Quarterly Revenue Growth (QoQ %) using LAG window function
WITH qtr AS (
    SELECT quarter,
           ROUND(SUM(net_revenue), 2) AS net_revenue,
           ROUND(SUM(gross_profit), 2) AS gross_profit,
           ROUND(100.0 * AVG(discount_pct), 2) AS avg_discount_pct
    FROM fct_orders
    GROUP BY quarter
)
SELECT quarter,
       net_revenue,
       gross_profit,
       avg_discount_pct,
       ROUND(100.0 * (net_revenue - LAG(net_revenue) OVER (ORDER BY quarter))
             / NULLIF(LAG(net_revenue) OVER (ORDER BY quarter), 0), 2) AS qoq_growth_pct
FROM qtr
ORDER BY quarter;

-- 3. West Region Q3 2026 Margin-Compression Root-Cause Drilldown
SELECT r.region_name,
       o.quarter,
       COUNT(o.order_id) AS orders,
       ROUND(SUM(o.list_amount), 2) AS list_amount,
       ROUND(SUM(o.net_revenue), 2) AS net_revenue,
       ROUND(100.0 * AVG(o.discount_pct), 2) AS avg_discount_pct,
       ROUND(100.0 * SUM(o.gross_profit) / NULLIF(SUM(o.net_revenue), 0), 2) AS gross_margin_pct
FROM fct_orders o
JOIN dim_regions r ON o.region_id = r.region_id
WHERE r.region_name = 'West'
GROUP BY r.region_name, o.quarter
ORDER BY o.quarter;

-- 4. Churn Rate & Lost ARR by Segment and Region
SELECT r.region_name,
       c.segment,
       COUNT(*) AS total_accounts,
       SUM(CASE WHEN s.status = 'Churned' THEN 1 ELSE 0 END) AS churned_accounts,
       ROUND(100.0 * SUM(CASE WHEN s.status = 'Churned' THEN 1 ELSE 0 END) / COUNT(*), 2) AS churn_rate_pct,
       ROUND(SUM(CASE WHEN s.status = 'Churned' THEN s.mrr * 12 ELSE 0 END), 2) AS lost_arr
FROM fct_subscriptions s
JOIN dim_regions r ON s.region_id = r.region_id
JOIN dim_customers c ON s.customer_id = c.customer_id
GROUP BY r.region_name, c.segment
ORDER BY churn_rate_pct DESC;

-- 5. Top 10 Customers by Revenue & Cumulative Share (Pareto Analysis)
WITH cust_rev AS (
    SELECT c.company_name,
           c.segment,
           ROUND(SUM(o.net_revenue), 2) AS revenue
    FROM fct_orders o
    JOIN dim_customers c ON o.customer_id = c.customer_id
    GROUP BY c.company_name, c.segment
)
SELECT company_name,
       segment,
       revenue,
       ROUND(100.0 * SUM(revenue) OVER (ORDER BY revenue DESC)
             / NULLIF(SUM(revenue) OVER (), 0), 2) AS cumulative_pct
FROM cust_rev
ORDER BY revenue DESC
LIMIT 10;

-- 6. Product Category Profitability & Margin Ranking
SELECT p.category,
       SUM(o.quantity) AS units_sold,
       ROUND(SUM(o.net_revenue), 2) AS net_revenue,
       ROUND(SUM(o.gross_profit), 2) AS gross_profit,
       ROUND(100.0 * SUM(o.gross_profit) / NULLIF(SUM(o.net_revenue), 0), 2) AS gross_margin_pct,
       RANK() OVER (ORDER BY SUM(o.gross_profit) DESC) AS profit_rank
FROM fct_orders o
JOIN dim_products p ON o.product_id = p.product_id
GROUP BY p.category
ORDER BY profit_rank;
