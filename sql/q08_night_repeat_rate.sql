-- Q8: of customers with >=1 night order since launch, % with >=2
WITH c AS (SELECT customer_id, COUNT(*) AS n FROM orders
           WHERE since_launch = 1 AND is_night = 1 GROUP BY customer_id)
SELECT COUNT(*) AS night_customers, SUM(n >= 2) AS repeaters,
       ROUND(100.0 * SUM(n >= 2) / COUNT(*), 2) AS night_repeat_rate_pct FROM c;
