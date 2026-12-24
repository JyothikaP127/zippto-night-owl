-- Q9: refund rate = refunded GMV / GMV (attributed to the original order's period) since launch
SELECT CASE o.is_night WHEN 1 THEN 'night' ELSE 'day' END AS period,
       ROUND(SUM(o.gmv),2) AS gmv, ROUND(COALESCE(SUM(r.refund_gmv),0),2) AS refunded_gmv,
       ROUND(100.0 * COALESCE(SUM(r.refund_gmv),0) / SUM(o.gmv), 2) AS refund_rate_pct
FROM orders o LEFT JOIN refunds r USING (order_id)
WHERE o.since_launch = 1 GROUP BY o.is_night ORDER BY o.is_night DESC;
