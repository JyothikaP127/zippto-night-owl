-- Q3: share of orders since launch that are night orders
SELECT ROUND(100.0 * SUM(is_night) / COUNT(*), 2) AS night_share_pct,
       SUM(is_night) AS night_orders, COUNT(*) AS total_orders
FROM orders WHERE since_launch = 1;
