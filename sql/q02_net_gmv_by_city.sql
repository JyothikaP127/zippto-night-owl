-- Q2: net GMV (GMV - refunds) by city since launch, ranked
SELECT RANK() OVER (ORDER BY SUM(o.gmv) - COALESCE(SUM(r.refund_gmv),0) DESC) AS rnk,
       o.city,
       ROUND(SUM(o.gmv),2) AS gmv,
       ROUND(COALESCE(SUM(r.refund_gmv),0),2) AS refunds,
       ROUND(SUM(o.gmv) - COALESCE(SUM(r.refund_gmv),0),2) AS net_gmv
FROM orders o LEFT JOIN refunds r USING (order_id)
WHERE o.since_launch = 1
GROUP BY o.city ORDER BY net_gmv DESC;
