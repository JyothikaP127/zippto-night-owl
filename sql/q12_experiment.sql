-- Q12: night orders per assigned user since launch (users with 0 orders stay in denominator)
WITH n AS (SELECT customer_id, COUNT(*) AS night_orders FROM orders
           WHERE since_launch = 1 AND is_night = 1 GROUP BY customer_id)
SELECT e.experiment_group, COUNT(*) AS assigned_users,
       COALESCE(SUM(n.night_orders),0) AS night_orders,
       ROUND(COALESCE(SUM(n.night_orders),0) * 1.0 / COUNT(*), 4) AS night_orders_per_user
FROM experiment e LEFT JOIN n USING (customer_id)
GROUP BY e.experiment_group;
