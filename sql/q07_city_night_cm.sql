-- Q7: contribution margin per NIGHT order by city (city's own night-enabled store cost)
WITH n AS (
  SELECT o.city, COUNT(*) AS orders,
         SUM(p.gm * (o.gmv - o.discount) + o.delivery_fee - rc.rider_cost_per_order - p.pack) AS var_margin
  FROM orders o JOIN rider_cost rc ON rc.hour = o.hour_ist, params p
  WHERE o.since_launch = 1 AND o.is_night = 1 GROUP BY o.city),
sc AS (
  SELECT s.city, COUNT(*) AS n_stores, COUNT(*) * p.nights * p.store_night_cost AS store_cost
  FROM stores s, params p WHERE s.night_enabled = 1 GROUP BY s.city)
SELECT n.city, n.orders, sc.n_stores, ROUND(sc.store_cost,0) AS store_cost,
       ROUND(n.var_margin * 1.0 / n.orders, 2) AS var_margin_per_order,
       ROUND(sc.store_cost * 1.0 / n.orders, 2) AS store_cost_per_order,
       ROUND((n.var_margin - sc.store_cost) * 1.0 / n.orders, 2) AS cm_per_night_order
FROM n JOIN sc USING (city) ORDER BY cm_per_night_order ASC;
